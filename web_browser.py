"""Read public web pages and extract their text in an isolated Playwright browser."""

from dataclasses import dataclass
import html
from html.parser import HTMLParser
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
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit

from chat_routing import SEARCH_DETAILS, clean_query, topic_words

try:
    from playwright.sync_api import Error as PlaywrightError, sync_playwright
except ModuleNotFoundError:
    sync_playwright = None


WEB_AVAILABLE = sync_playwright is not None
MAX_BYTES = 2_000_000
MAX_PAGES = 3
READ_ERRORS = (OSError, http.client.HTTPException, RuntimeError, ValueError) + ((PlaywrightError,) if WEB_AVAILABLE else ())
PART_NUMBER = re.compile(r"\b[a-z]+\d+[a-z0-9]*(?:-[a-z0-9]+)+-[a-z]?\d+[a-z0-9]*\b", re.IGNORECASE)
VARIANT = re.compile(r"\b[a-z]+\d+[a-z0-9]*-[a-z]\d+\b", re.IGNORECASE)
PIN_COUNT = re.compile(r"\b(\d+)[ -]?pins?\b", re.IGNORECASE)


@dataclass(frozen=True)
class WebPage:
    url: str
    title: str
    text: str
    links: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class SearchHit:
    url: str
    title: str = ""
    snippet: str = ""


class UnverifiedSearch(RuntimeError):
    def __init__(self, topic, related):
        super().__init__(f"The search did not verify any relevant pages for {topic}.")
        self.related = tuple(related)


def part_numbers(topic):
    parts = PART_NUMBER.findall(topic)
    identifiers = {part.casefold(): part for part in parts or VARIANT.findall(topic)}
    # A single short variant keeps qualifiers like "pinout" in its search.
    return list(identifiers.values()) if parts or len(identifiers) > 1 else []


def board_family(topic):
    variant = VARIANT.search(topic)
    return variant[0] if variant and PIN_COUNT.search(topic) and not part_numbers(topic) else ""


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


class StaticPageText(HTMLParser):
    """Extract readable text when a sandboxed browser cannot start."""

    blocks = frozenset("address article blockquote br div h1 h2 h3 h4 h5 h6 li main p pre section tr".split())
    hidden = frozenset("footer nav noscript script style template".split())

    def __init__(self, collect_links=False):
        super().__init__()
        self.text, self.main, self.title = [], [], []
        self.skipped = []
        self.regions = []
        self.in_title = False
        self.links = []
        self.collect_links = collect_links
        self.href = None
        self.anchor = []

    def handle_starttag(self, tag, attrs):
        if self.collect_links and tag == "a" and len(self.links) < 180:
            self.href = dict(attrs).get("href")
            self.anchor = []
        if tag in self.hidden:
            self.skipped.append(tag)
        elif not self.skipped:
            if tag == "title":
                self.in_title = True
            elif tag in ("main", "article"):
                self.regions.append(tag)
            if tag in ("h1", "h2", "h3", "h4"):
                self.handle_data("\n" + "#" * int(tag[1]) + " ")
            elif tag in ("td", "th"):
                self.handle_data(" | ")
            elif tag in self.blocks:
                self.handle_data("\n")

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, "".join(self.anchor)))
            self.href = None
        if self.skipped:
            if self.skipped[-1] == tag:
                self.skipped.pop()
        elif tag == "title":
            self.in_title = False
        else:
            if tag in self.blocks:
                self.handle_data("\n")
            if self.regions and self.regions[-1] == tag:
                self.regions.pop()

    def handle_data(self, data):
        if self.href:
            self.anchor.append(data)
        if self.skipped:
            return
        if self.in_title:
            self.title.append(data)
        else:
            self.text.append(data)
            if self.regions:
                self.main.append(data)


def read_page(page, url, user_agent, deadline, cancel, *, collect_links=False):
    links = ()
    if page is not None:
        url = load_page(page, url, user_agent, deadline, cancel)
        reader = page.locator("main, article, [role=main]").first
        title = page.title()
        if not title.strip():
            heading = page.locator("h1").first
            title = heading.inner_text(timeout=1000) if heading.count() else ""
        if collect_links:
            links = tuple((href, label) for href, label in page.locator("a[href]").evaluate_all(
                "nodes => nodes.slice(0, 180).map(a => [a.getAttribute('href'), a.textContent])"
            ))
        text = (reader if reader.count() else page.locator("body")).evaluate(
            r"""node => {
                for (const heading of node.querySelectorAll('h1, h2, h3, h4')) {
                    heading.prepend('#'.repeat(Number(heading.tagName[1])) + ' ');
                }
                for (const table of node.querySelectorAll('table')) {
                    const rows = Array.from(table.rows, row => Array.from(row.cells,
                        cell => cell.innerText.replace(/\s+/g, ' ').trim()).join(' | '));
                    const block = document.createElement('pre');
                    block.textContent = rows.join('\n\n');
                    table.replaceWith(block);
                }
                return node.innerText;
            }""", timeout=min(5000, time_left(deadline, cancel) * 1000)
        ).strip()
    else:
        url, markup = fetch_document(url, user_agent, deadline, cancel)
        parsed = StaticPageText(collect_links)
        parsed.feed(markup)
        parsed.close()
        title = "".join(parsed.title)
        text = "".join(parsed.main).strip() or "".join(parsed.text).strip()
        text = re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", text)
        links = tuple(parsed.links)
    if not text:
        raise ValueError("The page did not contain readable text.")
    return WebPage(url, " ".join(title.split())[:160] or urlsplit(url).hostname, text[:40000], links)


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
    stop_at = min(deadline, time.monotonic() + 4)
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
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
    data = json.loads(output)
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        return []
    return [
        SearchHit(item["url"], str(item.get("title") or ""), str(item.get("snippet") or ""))
        for item in data["results"]
        if isinstance(item, dict) and isinstance(item.get("url"), str)
    ]


def search_results(query, domain, user_agent, deadline, cancel, *, fallback=False):
    if not fallback:
        return wigolo_results(query, domain, deadline, cancel)
    if domain:
        query += f" site:{domain}"
    url = "https://search.yahoo.co.jp/search?" + urlencode({"p": query, "ei": "UTF-8"})
    _, markup = fetch_document(url, user_agent, deadline, cancel)
    parsed = StaticPageText(collect_links=True)
    parsed.feed(markup)
    parsed.close()
    extra = {}
    for href, label in parsed.links:
        title = " ".join(label.split())
        if title and href.startswith(("https://", "http://")):
            extra.setdefault(href, SearchHit(href, title[:240]))
    return list(extra.values())


def identifier_match(identifier, heading):
    pattern = r"[-_\s]?".join(re.escape(part) for part in identifier.split("-"))
    return bool(re.search(rf"\b{pattern}\b", heading, re.IGNORECASE))


def topic_match(topic, title, url, evidence, *, candidate=False):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").removeprefix("www.")
    if host in ("bing.com", "google.com", "search.google", "duckduckgo.com", "search.yahoo.com", "search.yahoo.co.jp", "baidu.com"):
        return False
    terms = topic_words(topic)
    if not terms:
        return False
    heading = f"{title} {parts.hostname} {parts.path}"
    identifiers = part_numbers(topic)
    if identifiers:
        return any(identifier_match(part, heading) for part in identifiers)
    for variant in VARIANT.findall(topic):
        if not identifier_match(variant, heading):
            return False
        heading += " " + variant
    identifying = topic_words(heading)
    subjects = terms - SEARCH_DETAILS
    if subjects and not subjects & identifying:
        return False
    evidence = evidence[:10000]
    if pins := PIN_COUNT.search(topic):
        # A pinout page may discuss several boards. Require the requested model in the heading.
        model = re.search(r"\b[a-z]+\d+-[a-z]\d+(?:-[a-z0-9]+)+\b", topic, re.I)
        if model and not identifier_match(model[0], heading):
            return False
        if re.search(r"\boctal\b", topic, re.I) and not re.search(r"\boctal\b", heading, re.I):
            return False
        if not candidate and not re.search(rf"\b{pins[1]}[ -]?pins?\b", f"{heading} {evidence}", re.I):
            return False
        identifying.update((pins[1], "pin"))
    # Search listings often lack a snippet. Check the full page before accepting it.
    if candidate:
        return bool(terms & identifying)
    # Shared family names alone cannot establish a particular revision or version.
    for version in re.findall(r"\b(?:[a-z]+)?\d+(?:\.\d+)*\b", PIN_COUNT.sub("", topic), re.I):
        if not re.search(rf"\b{re.escape(version)}\b", f"{heading} {evidence}", re.I):
            return False
    found = terms & (identifying | topic_words(evidence))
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


def verified_pages(page, cancel, deadline, urls, query, topic, domain, links):
    user_agent = page.evaluate("navigator.userAgent") if page is not None else "AI Starter/1.0"
    pages = []
    errors = []
    visited = set()

    def read_urls(links_to_read, subject, limit, *, discover=0, match=topic_match, until=deadline):
        for url in links_to_read:
            if cancel.is_set() or len(pages) >= limit or time.monotonic() >= until:
                break
            try:
                key = (subject, canonical_url(url))
                if key in visited:
                    continue
                visited.add(key)
                found = read_page(page, url, user_agent, until, cancel, collect_links=bool(discover))
                if (not urls or topic) and not match(subject, found.title, found.url, found.text):
                    if discover:
                        host = urlsplit(found.url).hostname
                        family = subject.rsplit("-", 1)[0]
                        related = {}
                        for href, label in found.links:
                            target = urljoin(found.url, href)
                            if urlsplit(target).hostname != host or canonical_url(target) == key[1]:
                                continue
                            exact = topic_match(subject, label, target, "")
                            if exact or topic_match(family, label, target, ""):
                                related[canonical_url(target)] = int(not exact)
                        read_urls(sorted(related, key=related.get)[:2], subject, limit, discover=discover - 1, until=until)
                    continue
                if all(canonical_url(item.url) != canonical_url(found.url) for item in pages):
                    pages.append(found)
            except InterruptedError:
                raise
            except READ_ERRORS as error:
                errors.append(str(error))

    def result_batches(phrase, scope, until):
        before = len(pages)
        for fallback in (False, True):
            if len(pages) > before or cancel.is_set() or time.monotonic() >= until:
                break
            try:
                yield search_results(phrase, scope, user_agent, until, cancel, fallback=fallback)
            except InterruptedError:
                raise
            except READ_ERRORS as error:
                errors.append(str(error))

    if urls:
        read_urls(urls, topic, MAX_PAGES)
    else:
        parts = part_numbers(topic)
        comparison = len(parts) > 1
        board = board_family(topic)
        family = parts[0].rsplit("-", 1)[0] if len(parts) == 1 else board
        # Exact part-number searches leave time to check the product family for related documents.
        exact_deadline = deadline - 12 if family else deadline
        attempts = [(part.replace("-", " "), domain, part) for part in parts[:MAX_PAGES]]
        if not comparison:
            subject = parts[0] if parts else topic
            if parts:
                attempts.insert(0, (f'"{subject}"', domain, subject))
            if board:
                keywords = re.sub(r"\b(?:full|specs?|specifications?)\b", "", topic, flags=re.I)
                attempts.append((" ".join(keywords.replace(board + "-", board + " ").split()), domain, subject))
            attempts.extend(((query, domain, subject), (clean_query(topic), "", subject)))
        for index, (phrase, scope, subject) in enumerate(dict.fromkeys(attempts)):
            if (cancel.is_set() or len(pages) >= (MAX_PAGES if comparison else 2)
                    or not phrase or time.monotonic() >= exact_deadline):
                break
            until = exact_deadline
            if comparison:
                remaining = len(attempts) - index
                now = time.monotonic()
                until = now + (exact_deadline - now) / remaining
            for hits in result_batches(phrase, scope, until):
                matching = [hit.url for hit in hits if topic_match(subject, hit.title, hit.url, hit.snippet)]
                if not parts:
                    matching.extend(hit.url for hit in hits if hit.url not in matching
                                    and topic_match(subject, hit.title, hit.url, hit.snippet, candidate=True))
                if board:
                    matching = matching[:3]
                discover = 2 if comparison and not matching else 0
                if discover:
                    prefix = subject.split("-", 1)[0].casefold()
                    matching = [hit.url for hit in hits if prefix in topic_words(f"{hit.title} {hit.url}")][:2]
                read_urls([*links, *matching] if index == 0 else matching, subject,
                          len(pages) + 1 if comparison else MAX_PAGES, discover=discover, until=until)
        if not pages and family:
            def matches_family(subject, title, url, _evidence):
                try:
                    path = urlsplit(url).path
                except ValueError:
                    return False
                return identifier_match(subject, f"{title} {path}")

            scope = "espressif.com" if board.lower().startswith("esp32-") else domain
            for hits in result_batches(family, scope, deadline):
                related = (hit.url for hit in hits if matches_family(family, hit.title, hit.url, ""))
                read_urls(related, family, 2, match=matches_family)
            if pages and not cancel.is_set():
                raise UnverifiedSearch(topic, pages)
    if cancel.is_set():
        raise InterruptedError
    if not pages:
        if urls:
            detail = errors[0] if errors else "No readable pages were returned."
            raise RuntimeError(f"Web browsing could not read the requested pages. {detail}")
        raise RuntimeError(f"The search did not verify any relevant pages for {topic}.")
    return pages


def browse(cancel, *, urls=(), query="", topic="", domain="", links=()):
    deadline = time.monotonic() + 30
    topic = topic or query
    if not urls and not topic_words(query):
        raise ValueError("A specific search topic is needed before browsing.")
    if WEB_AVAILABLE:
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
                    return verified_pages(context.new_page(), cancel, deadline, urls, query, topic, domain, links)
                finally:
                    browser.close()
        except PlaywrightError:
            # Keep the browser sandbox required even on hosts that restrict browser namespaces.
            pass
    return verified_pages(None, cancel, deadline, urls, query, topic, domain, links)
