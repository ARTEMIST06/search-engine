"""A polite, strictly-limited web crawler (breadth-first).

Politeness and safety limits are the point of this module, not an
afterthought:

- ``max_pages`` / ``max_depth`` hard caps — a crawl always terminates.
- Same-domain only by default, so one seed cannot wander the whole web.
- ``robots.txt`` is honoured (via ``urllib.robotparser``).
- A delay between requests to the same host, a per-request timeout, a
  response-size cap, and HTML-only content.
- An identifying ``User-Agent`` so site owners can see who is crawling.

The fetcher and robots check are injectable callables, which is how the
tests exercise the crawler fully offline against fake pages.
"""

import time
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import deque
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Callable

USER_AGENT = "MiniSearchBot/1.0 (educational crawler; respects robots.txt)"
MAX_RESPONSE_BYTES = 1_000_000  # 1 MB per page is plenty for text


@dataclass
class CrawledPage:
    url: str
    title: str
    text: str
    links: list[str] = field(default_factory=list)


class _PageParser(HTMLParser):
    """Extract title, visible text and links from HTML.

    ``script``/``style`` content is skipped — it is code, not document
    text, and would pollute the index.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []
        self._in_title = False
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in ("script", "style", "noscript"):
            self._skip_depth += 1
        elif tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style", "noscript") and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth:
            return
        text = data.strip()
        if not text:
            return
        if self._in_title:
            self.title_parts.append(text)
        else:
            self.text_parts.append(text)

    @property
    def title(self) -> str:
        return " ".join(self.title_parts).strip()

    @property
    def text(self) -> str:
        return " ".join(self.text_parts)


def parse_html(html: str, base_url: str) -> CrawledPage:
    parser = _PageParser()
    parser.feed(html)
    links = [normalize_url(urllib.parse.urljoin(base_url, href))
             for href in parser.links]
    return CrawledPage(url=base_url, title=parser.title or base_url,
                       text=parser.text, links=[l for l in links if l])


def normalize_url(url: str) -> str | None:
    """Canonical form for dedupe, or ``None`` if not a crawlable http(s) URL.

    Fragments (``#section``) are dropped — they point inside a page we
    already have. Query strings are kept (they can change content).
    """
    parts = urllib.parse.urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    path = parts.path or "/"
    return urllib.parse.urlunparse(
        (parts.scheme, parts.netloc.lower(), path, "", parts.query, ""))


def default_fetch(url: str, timeout: float = 10.0) -> str | None:
    """Fetch one page as text, or ``None`` on any failure / non-HTML."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get_content_type()
            if content_type != "text/html":
                return None
            raw = response.read(MAX_RESPONSE_BYTES)
            charset = response.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, errors="replace")
    except Exception:
        return None  # DNS, HTTP errors, timeouts: skip the page, keep crawling


class RobotsChecker:
    """Per-domain robots.txt cache."""

    def __init__(self):
        self._parsers: dict[str, urllib.robotparser.RobotFileParser] = {}

    def can_fetch(self, url: str) -> bool:
        parts = urllib.parse.urlparse(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._parsers:
            parser = urllib.robotparser.RobotFileParser()
            parser.set_url(origin + "/robots.txt")
            try:
                parser.read()
            except Exception:
                # Unreachable robots.txt: standard practice is to treat
                # it as "no restrictions stated". Our page/depth/delay
                # limits still apply either way.
                parser = urllib.robotparser.RobotFileParser()
                parser.parse([])
            self._parsers[origin] = parser
        return self._parsers[origin].can_fetch(USER_AGENT, url)


def crawl(
    seed_url: str,
    max_pages: int = 20,
    max_depth: int = 2,
    same_domain: bool = True,
    delay: float = 1.0,
    fetch: Callable[[str], str | None] = default_fetch,
    can_fetch: Callable[[str], bool] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[CrawledPage]:
    """Breadth-first crawl from ``seed_url`` within the given limits.

    BFS (a queue) means pages closest to the seed are fetched first, so
    hitting ``max_pages`` still yields the most relevant part of a site.
    """
    seed = normalize_url(seed_url)
    if seed is None:
        raise ValueError(f"not a valid http(s) URL: {seed_url!r}")
    if can_fetch is None:
        can_fetch = RobotsChecker().can_fetch
    seed_domain = urllib.parse.urlparse(seed).netloc

    pages: list[CrawledPage] = []
    visited = {seed}
    queue: deque[tuple[str, int]] = deque([(seed, 0)])

    while queue and len(pages) < max_pages:
        url, depth = queue.popleft()
        if not can_fetch(url):
            continue
        if pages and delay > 0:
            sleep(delay)  # politeness: don't hammer the host
        html = fetch(url)
        if html is None:
            continue
        page = parse_html(html, url)
        pages.append(page)

        if depth >= max_depth:
            continue
        for link in page.links:
            if link in visited:
                continue
            if same_domain and urllib.parse.urlparse(link).netloc != seed_domain:
                continue
            visited.add(link)
            queue.append((link, depth + 1))
    return pages
