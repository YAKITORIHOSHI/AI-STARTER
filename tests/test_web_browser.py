import socket
import time
import unittest
from threading import Event
from unittest.mock import patch

from web_browser import fetch_document, message_urls, public_target


class WebBrowserTest(unittest.TestCase):
    def test_extracts_each_url_once_from_markdown_and_prose(self):
        message = "Read [intro](https://playwright.dev/docs/intro) and https://playwright.dev/docs/intro."
        self.assertEqual(message_urls(message), ["https://playwright.dev/docs/intro"])

    def test_rejects_private_dns_addresses(self):
        addresses = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 443))]
        with patch("web_browser.socket.getaddrinfo", return_value=addresses):
            with self.assertRaisesRegex(ValueError, "public Internet"):
                public_target("https://example.org/")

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
