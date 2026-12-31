"""Read public web pages and extract their text in an isolated Playwright browser."""

import base64
import binascii
from dataclasses import dataclass
import html
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import time
from urllib.parse import parse_qs, parse_qsl, quote, urlencode, urljoin, urlsplit

from chat_routing import clean_query, topic_words

try:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright
except ModuleNotFoundError:
    sync_playwright = None


WEB_AVAILABLE = sync_playwright is not None
MAX_BYTES = 2_000_000
MAX_PAGES = 3
READ_ERRORS = (OSError, http.client.HTTPException, RuntimeError, ValueError)


@dataclass(frozen=True)
class WebPage:
    url: str
    title: str
    text: str


@dataclass(frozen=True)
class SearchHit:
    url: str
    title: str = ""
    snippet: str = ""


def message_urls(message):
    urls = {}
    for match in re.findall(r"""https?://[^\s<>"'`]+""", message, flags=re.IGNORECASE):
        url = match.rstrip(".,;!?")
        for opener, closer in (("(", ")"), ("[", "]")):
            while url.endswith(closer) and url.count(closer) > url.count(opener):
                url = url[:-1]
        urls[url] = None
    return list(urls)[:MAX_PAGES]


def public_target(url):
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.password is not None
            or re.search(r"[\x00-\x20\x7f\\]", url)):
        raise ValueError("Enter a public HTTP or HTTPS URL without credentials.")
    host = parts.hostname.rstrip(".").encode("idna").decode("ascii")
    port = parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)
    addresses = tuple(dict.fromkeys(
        result[4][0] for result in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ))
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError("Web browsing only opens public Internet addresses.")
    if not addresses:
        raise ValueError("Could not resolve the website.")
    return parts, host, port, addresses


class PublicConnection(http.client.HTTPConnection):
    def __init__(self, host, port, addresses, secure, timeout):
        self.default_port = 443 if secure else 80
        super().__init__(host, port, timeout=timeout)
        self.addresses = addresses
        self.secure = secure

    def connect(self):
        # Dial the checked address directly while keeping the original name for Host and HTTPS verification.
        for address in self.addresses:
            try:
                self.sock = socket.create_connection((address, self.port), self.timeout)
                if self.secure:
                    self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)
                return
            except OSError as error:
                self.close()
                last_error = error
        raise last_error


def time_left(deadline, cancel):
    if cancel.is_set():
        raise InterruptedError
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("The web request timed out.")
    return remaining


def fetch_document(url, user_agent, deadline, cancel):
    for _ in range(6):
        time_left(deadline, cancel)
        parts, host, port, addresses = public_target(url)
        target = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if parts.query:
            target += "?" + quote(parts.query, safe="%=&?/:@!$'()*+,;~-._")
        connection = PublicConnection(host, port, addresses, parts.scheme == "https",
                                      timeout=min(6, time_left(deadline, cancel)))
        try:
            connection.request("GET", target, headers={
                "User-Agent": user_agent,
                "Accept": "text/html, application/xhtml+xml, text/plain",
                "Accept-Encoding": "identity",
            })
            with connection.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                    url = urljoin(url, response.getheader("Location"))
                    continue
                if not 200 <= response.status < 300:
                    raise RuntimeError(f"{host} returned HTTP {response.status}.")
                mime = response.headers.get_content_type()
                if mime not in ("text/html", "application/xhtml+xml", "text/plain"):
                    raise ValueError(f"{host} did not return a text web page.")
                body = bytearray()
                while chunk := response.read1(65536):
                    time_left(deadline, cancel)
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise ValueError(f"The page at {host} is too large to read.")
                encoding = response.headers.get_content_charset() or "utf-8"
                try:
                    content = body.decode(encoding, errors="replace")
                except LookupError:
                    content = body.decode("utf-8", errors="replace")
                return url, (f"<pre>{html.escape(content)}</pre>" if mime == "text/plain" else content)
        finally:
            connection.close()
    raise RuntimeError("The website redirected too many times.")


def load_page(page, url, user_agent, deadline, cancel):
    url, markup = fetch_document(url, user_agent, deadline, cancel)
    timeout = min(5000, time_left(deadline, cancel) * 1000)
    page.set_content(markup, wait_until="domcontentloaded", timeout=timeout)
    return url


def wigolo_results(query, domain, deadline, cancel):
    bundled = Path(__file__).resolve().with_name("tools") / ("wigolo.exe" if os.name == "nt" else "wigolo")
    executable = str(bundled) if bundled.is_file() else shutil.which("wigolo")
    if not executable:
        cached = Path.home().glob(".npm/_npx/*/node_modules/.bin/wigolo")
        executable = next((str(path) for path in cached if path.is_file()), None)
    if not executable:
        return []
    command = [executable, "search", query, "--search-depth=fast", "--read=0", "--max-results=8", "--json"]
    if domain:
        command.append(f"--include-domains={domain}")
    stop_at = min(deadline, time.monotonic() + 9)
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            while True:
                try:
                    output, _ = process.communicate(timeout=min(0.2, time_left(stop_at, cancel)))
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
        if process.returncode != 0:
            return []
    return [
        SearchHit(item["url"], item.get("title", ""), item.get("snippet", ""))
        for item in json.loads(output).get("results", [])
        if isinstance(item, dict) and isinstance(item.get("url"), str)
    ]


def search_results(page, query, domain, user_agent, deadline, cancel):
    try:
        results = wigolo_results(query, domain, deadline, cancel)
    except InterruptedError:
        raise
    except (OSError, ValueError):
        results = []
    if results:
        return results
    if domain:
        query += f" site:{domain}"
    url = "https://www.bing.com/search?" + urlencode({"q": query, "adlt": "strict"})
    url = load_page(page, url, user_agent, deadline, cancel)
    links = page.locator("#b_results .b_algo").evaluate_all(
        """(rows) => rows.slice(0, 8).map(row => {
            const link = row.querySelector('h2 a');
            return [link?.getAttribute('href'), link?.textContent || '', row.querySelector('p')?.textContent || ''];
        })"""
    )
    results = []
    for link, title, snippet in links:
        if not link:
            continue
        target = urljoin(url, link)
        parts = urlsplit(target)
        if parts.hostname == "www.bing.com" and parts.path == "/ck/a":
            encoded = parse_qs(parts.query).get("u", [""])[0]
            if not encoded.startswith("a1"):
                continue
            encoded = encoded[2:]
            try:
                target = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
            except (binascii.Error, UnicodeDecodeError):
                continue
        if urlsplit(target).scheme in ("http", "https"):
            results.append(SearchHit(target, title, snippet))
    return results


def topic_match(topic, title, url, evidence):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").removeprefix("www.")
    if host in ("bing.com", "google.com", "search.google", "duckduckgo.com", "search.yahoo.com", "baidu.com"):
        return False
    terms = topic_words(topic)
    if not terms:
        return False
    identifying = topic_words(f"{title} {parts.hostname} {parts.path}")
    found = terms & (identifying | topic_words(evidence[:10000]))
    needed = min(len(terms), max(2, (len(terms) * 3 + 4) // 5))
    return bool(terms & identifying) and len(found) >= needed


def canonical_url(url):
    parts = urlsplit(url)
    host = parts.netloc.casefold()
    query = urlencode([
        (name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if not name.casefold().startswith("utm_") and name.casefold() != "queryid"
    ])
    return f"{parts.scheme}://{host}{parts.path.rstrip('/')}" + (f"?{query}" if query else "")


def browse(question, cancel, *, query="", topic="", domain="", links=()):
    if not WEB_AVAILABLE:
        raise RuntimeError("Web browsing requires Playwright. Start the app with run_qwen_chat.sh.")
    deadline = time.monotonic() + 30
    requested = message_urls(question)
    query = query or clean_query(question)
    topic = topic or query
    if not requested and not topic_words(query):
        raise ValueError("A specific search topic is needed before browsing.")
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel="chrome" if shutil.which("google-chrome") else None,
                headless=True, chromium_sandbox=True, timeout=10000,
            )
            try:
                context = browser.new_context(java_script_enabled=False, service_workers="block",
                                              accept_downloads=False, offline=True)
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                user_agent = page.evaluate("navigator.userAgent")
                pages = []
                errors = []
                visited = set()

                def read_urls(urls):
                    for url in urls:
                        if cancel.is_set() or len(pages) == MAX_PAGES or time.monotonic() >= deadline:
                            break
                        try:
                            key = canonical_url(url)
                            if key in visited:
                                continue
                            visited.add(key)
                            final_url = load_page(page, url, user_agent, deadline, cancel)
                            reader = page.locator("main, article, [role=main]").first
                            text = (reader if reader.count() else page.locator("body")).inner_text(timeout=5000).strip()
                            if not text:
                                raise ValueError("The page did not contain readable text.")
                            title = " ".join(page.title().split())[:160]
                            if not title:
                                heading = page.locator("h1").first
                                title = heading.inner_text(timeout=1000).strip() if heading.count() else ""
                            title = title or urlsplit(final_url).hostname
                            if not requested and not topic_match(topic, title, final_url, text):
                                continue
                            if all(canonical_url(item.url) != canonical_url(final_url) for item in pages):
                                pages.append(WebPage(final_url, title, text[:40000]))
                        except InterruptedError:
                            raise
                        except (*READ_ERRORS, PlaywrightError) as error:
                            errors.append(str(error))

                if requested:
                    read_urls(requested)
                else:
                    attempts = list(dict.fromkeys(((query, domain), (clean_query(topic), ""))))
                    for index, (phrase, scope) in enumerate(attempts):
                        if len(pages) >= 2 or not phrase or time.monotonic() >= deadline:
                            break
                        try:
                            hits = search_results(page, phrase, scope, user_agent, deadline, cancel)
                        except InterruptedError:
                            raise
                        except (*READ_ERRORS, PlaywrightError) as error:
                            errors.append(str(error))
                            hits = []
                        matching = [hit.url for hit in hits if topic_match(topic, hit.title, hit.url, hit.snippet)]
                        read_urls([*links, *matching] if index == 0 else matching)
                if cancel.is_set():
                    raise InterruptedError
                if not pages:
                    if requested:
                        detail = errors[0] if errors else "No readable pages were returned."
                        raise RuntimeError(f"Web browsing could not read the requested pages. {detail}")
                    raise RuntimeError(f"The search did not verify any relevant pages for {topic}.")
                return pages
            finally:
                browser.close()
    except PlaywrightError as error:
        raise RuntimeError(f"Could not use the Playwright browser. {error.message.splitlines()[0]}") from error
