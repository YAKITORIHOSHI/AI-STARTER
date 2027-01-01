import socket
import time
import unittest
from threading import Event
from unittest.mock import patch

from playwright.sync_api import Error as PlaywrightError

from web_browser import SearchHit, browse, fetch_document, message_urls, public_target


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
            page.locator.return_value.first.inner_text.side_effect = ["Email and calendar", "Arduino UNO R4 specifications"]
            pages = browse(Event(), query="Arduino UNO R4 specifications", topic="Arduino UNO R4", links=("https://www.hey.com/",))
            self.assertEqual([source.url for source in pages], [board.url])

    def test_reads_static_page_if_sandboxed_browser_cannot_start(self):
        url = "https://example.org/"
        markup = "<title>Example &amp; test</title><nav>Menu</nav><main><p>Readable text</p><script>bad()</script></main>"
        with (
            patch("web_browser.WEB_AVAILABLE", True),
            patch("web_browser.sync_playwright") as playwright,
            patch("web_browser.fetch_document", return_value=(url, markup)),
        ):
            launch = playwright.return_value.__enter__.return_value.chromium.launch
            launch.side_effect = PlaywrightError("No usable sandbox")
            page, = browse(Event(), urls=(url,))
            self.assertTrue(launch.call_args.kwargs["chromium_sandbox"])
            self.assertEqual((page.url, page.title, page.text), (url, "Example & test", "Readable text"))

    def test_search_uses_wigolo_and_public_page_reader_without_browser(self):
        hit = SearchHit("https://example.org/info", "Kotlin version", "Latest Kotlin release")
        with (
            patch("web_browser.WEB_AVAILABLE", False),
            patch("web_browser.wigolo_results", return_value=[hit]) as search,
            patch("web_browser.fetch_document", return_value=(hit.url, "<title>Kotlin version</title><p>Kotlin release</p>")),
        ):
            self.assertEqual(browse(Event(), query="Kotlin version")[0].url, hit.url)
            search.assert_called_once()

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
