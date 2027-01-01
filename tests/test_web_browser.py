import socket
import time
import unittest
from threading import Event
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError

from web_browser import SearchHit, UnverifiedSearch, WebPage, browse, fetch_document, message_urls, public_target, verified_pages


class WebBrowserTest(unittest.TestCase):
    def test_extracts_each_url_once_from_markdown_and_prose(self):
        message = "Read [intro](https://playwright.dev/docs/intro) and https://playwright.dev/docs/intro."
        self.assertEqual(message_urls(message), ["https://playwright.dev/docs/intro"])

    def test_rejects_private_dns_addresses(self):
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 443))]
        with patch("web_browser.socket.getaddrinfo", return_value=addresses):
            with self.assertRaisesRegex(ValueError, "public Internet"):
                public_target("https://example.org/")

    def test_automatic_search_filters_off_topic_suggested_links(self):
        board = SearchHit("https://docs.arduino.cc/hardware/uno-r4-minima", "Arduino UNO R4 Minima", "Arduino UNO R4 specs")
        with (
            patch("web_browser.WEB_AVAILABLE", True),
            patch("web_browser.sync_playwright") as playwright,
            patch("web_browser.search_results", return_value=[board]),
            patch("web_browser.load_page", side_effect=lambda page, url, *args: url),
        ):
            browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
            page = browser.new_context.return_value.new_page.return_value
            page.title.side_effect = ["HEY email", board.title]
            page.locator.return_value.first.evaluate.side_effect = ["Email and calendar", "Arduino UNO R4 specifications"]
            pages = browse(Event(), query="Arduino UNO R4 specifications", topic="Arduino UNO R4", links=("https://www.hey.com/",))
            self.assertEqual([source.url for source in pages], [board.url])

    def test_reads_static_page_if_sandboxed_browser_cannot_start(self):
        url = "https://example.org/"
        markup = ("<title>Example &amp; test</title><nav>Menu</nav><main><h2>Public record</h2>"
                  "<p>Readable text</p><script>bad()</script></main>")
        with (
            patch("web_browser.WEB_AVAILABLE", True),
            patch("web_browser.sync_playwright") as playwright,
            patch("web_browser.fetch_document", return_value=(url, markup)),
        ):
            launch = playwright.return_value.__enter__.return_value.chromium.launch
            launch.side_effect = PlaywrightError("No usable sandbox")
            page, = browse(Event(), urls=(url,))
            self.assertTrue(launch.call_args.kwargs["chromium_sandbox"])
            self.assertEqual((page.url, page.title, page.text), (url, "Example & test", "## Public record\n\nReadable text"))

    def test_search_uses_wigolo_and_public_page_reader_without_browser(self):
        hit = SearchHit("https://example.org/info", "Kotlin version", "Latest Kotlin release")
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.wigolo_results", return_value=[hit]) as search,
            patch("web_browser.fetch_document", return_value=(hit.url, "<title>Kotlin version</title><p>Kotlin release</p>")),
        ):
            self.assertEqual(browse(Event(), query="Kotlin version")[0].url, hit.url)
            search.assert_called_once()

    def test_off_topic_search_results_fall_back_to_a_second_provider_without_chromium(self):
        wrong = SearchHit("https://example.org/film", "Unrelated film")
        url = "https://example.org/kotlin/releases"
        markup = f'<a href="{url}">Kotlin release notes</a>'
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.wigolo_results", return_value=[wrong]),
            patch("web_browser.fetch_document", side_effect=[("https://search.yahoo.co.jp/search", markup),
                                                             (url, "<title>Kotlin release notes</title><p>Current release</p>")]),
        ):
            self.assertEqual(browse(Event(), query="Kotlin release")[0].url, url)

    def test_version_comparison_checks_each_part_number_separately(self):
        first = SearchHit("https://example.org/devkitc-v1", "ESP32-DevKitC V1", "First revision")
        second = SearchHit("https://example.org/devkitc-v4", "ESP32-DevKitC V4", "Fourth revision")
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.search_results", side_effect=[[second, first], [first, second]]) as search,
            patch("web_browser.read_page", side_effect=[WebPage(first.url, first.title, first.snippet),
                                                       WebPage(second.url, second.title, second.snippet)]),
        ):
            pages = browse(Event(), query="esp32 dev kits", topic="ESP32-DevKitC-V1 ESP32-DevKitC-V4")
        self.assertEqual([page.url for page in pages], [first.url, second.url])
        self.assertEqual([call.args[0] for call in search.call_args_list], ["ESP32 DevKitC V1", "ESP32 DevKitC V4"])

    def test_unreadable_hit_falls_back_and_sparse_listings_need_page_evidence(self):
        broken = SearchHit("https://example.org/a", "Kotlin version")
        empty = WebPage("https://example.org/b", "Kotlin", "Unrelated introduction")
        good = WebPage("https://example.org/c", "Kotlin", "Current version details")
        with (
            patch("web_browser.search_results", side_effect=[[broken], [SearchHit(p.url, p.title) for p in (empty, good)]]) as search,
            patch("web_browser.read_page", side_effect=[TimeoutError(), empty, good]),
        ):
            pages = verified_pages(None, Event(), time.monotonic() + 30, (), "Kotlin version", "Kotlin version", "", ())
        self.assertEqual(pages, [good])
        self.assertEqual([call.kwargs["fallback"] for call in search.call_args_list], [False, True])

    def test_cancelled_search_never_starts_the_fallback(self):
        with patch("web_browser.search_results", side_effect=InterruptedError) as search:
            with self.assertRaises(InterruptedError):
                verified_pages(None, Event(), time.monotonic() + 30, (), "Kotlin", "Kotlin", "", ())
        search.assert_called_once()

    def test_one_slow_model_lookup_leaves_time_for_the_next(self):
        topic = "ESP32-DevKitC-V1 ESP32-DevKitC-V4"
        page = WebPage("https://example.org/devkitc-v4", "ESP32-DevKitC V4", "Fourth revision")

        def search(phrase, _scope, _agent, until, _cancel, **_):
            if phrase.endswith("V1"):
                self.assertEqual(until, 85)
                clock.return_value = until
                raise TimeoutError
            self.assertEqual(until, 100)
            return [SearchHit(page.url, page.title)]

        with (
            patch("web_browser.time.monotonic", return_value=70) as clock,
            patch("web_browser.search_results", side_effect=search),
            patch("web_browser.read_page", return_value=page),
        ):
            self.assertEqual(verified_pages(None, Event(), 100, (), topic, topic, "", ()), [page])

    def test_short_board_variants_are_checked_individually(self):
        topic = "ESP32-S3 vs ESP32-C3"
        expected = [WebPage("https://example.org/" + part, part, "Pinout") for part in ("ESP32-S3", "ESP32-C3")]
        hits = [SearchHit(p.url, p.title) for p in reversed(expected)]
        with (
            patch("web_browser.search_results", return_value=hits),
            patch("web_browser.read_page", side_effect=expected) as read,
        ):
            self.assertEqual(verified_pages(None, Event(), time.monotonic()+30, (), topic, topic, "", ()), expected)
        self.assertEqual([call.args[1] for call in read.call_args_list], [p.url for p in expected])

    def test_single_part_number_search_prioritizes_the_identifier_and_filters_other_versions(self):
        wrong = SearchHit("https://example.org/devkitc-v4", "ESP32-DevKitC V4")
        right = SearchHit("https://example.org/devkitc-v1", "ESP32-DevKitC V1")
        expected = WebPage(right.url, right.title, "First revision")
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.search_results", return_value=[wrong, right]) as search,
            patch("web_browser.read_page", return_value=expected) as read,
        ):
            pages = browse(Event(), query="full specs ESP32-DevKitC-V1", topic="full specs ESP32-DevKitC-V1")
        self.assertEqual(pages, [expected])
        self.assertEqual(search.call_args_list[0].args[0], '"ESP32-DevKitC-V1"')
        read.assert_called_once()
        self.assertEqual(read.call_args.args[1], right.url)

    def test_missing_revision_returns_only_verified_same_family_links_as_related(self):
        different_model = SearchHit("https://example.org/esp32-s3-devkitc-1", "ESP32-S3-DevKitC-1")
        board = SearchHit("https://example.org/esp32-devkitc-v4", "ESP32-DevKitC V4")
        page = WebPage(board.url, board.title, "Fourth revision")
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.search_results", return_value=[different_model, board]),
            patch("web_browser.read_page", return_value=page) as read,
        ):
            with self.assertRaises(UnverifiedSearch) as caught:
                browse(Event(), query="ESP32-DevKitC-V1")
        self.assertEqual(caught.exception.related, (page,))
        read.assert_called_once()
        self.assertEqual(read.call_args.args[1], board.url)

    def test_family_search_retains_time_after_an_exact_query_expires(self):
        topic = "ESP32-DevKitC-V1"
        page = WebPage("https://example.org/esp32-devkitc-v4", "ESP32-DevKitC V4", "Fourth revision")

        def search(query, _domain, _user_agent, deadline, _cancel, **_):
            if query == '"ESP32-DevKitC-V1"':
                self.assertLess(deadline, 100)
                clock.return_value = deadline
                raise TimeoutError
            self.assertEqual((query, deadline), ("ESP32-DevKitC", 100))
            return [SearchHit(page.url, page.title)]

        with (
            patch("web_browser.time.monotonic", return_value=70) as clock,
            patch("web_browser.search_results", side_effect=search),
            patch("web_browser.read_page", return_value=page),
        ):
            with self.assertRaises(UnverifiedSearch) as caught:
                verified_pages(None, Event(), 100, (), topic, topic, "", ())
        self.assertEqual(caught.exception.related, (page,))

    def test_redirects_are_checked_before_a_new_connection(self):
        def resolve(host, port, **kwargs):
            address = "93.184.216.34" if host == "example.org" else "127.0.0.1"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

        with patch("web_browser.socket.getaddrinfo", side_effect=resolve):
            with patch("web_browser.PublicConnection") as connection:
                response = connection.return_value.getresponse.return_value.__enter__.return_value
                response.status = 302
                response.getheader.return_value = "http://127.0.0.1/"
                with self.assertRaisesRegex(ValueError, "public Internet"):
                    fetch_document("https://example.org/", "Test reader", time.monotonic() + 5, Event())
                connection.assert_called_once()
