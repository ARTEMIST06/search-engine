import unittest

from search_engine.crawler import crawl, normalize_url, parse_html

# A tiny fake website, served from a dict — no network in tests.
PAGES = {
    "http://example.com/": """
        <html><head><title>Home</title></head><body>
        <p>Welcome home</p>
        <a href="/about">About</a>
        <a href="/blog">Blog</a>
        <a href="http://other.com/external">External</a>
        <a href="/about#team">About team (fragment duplicate)</a>
        <script>var secret = "should not be indexed";</script>
        </body></html>""",
    "http://example.com/about": """
        <html><head><title>About</title></head><body>
        <p>About us</p><a href="/">Home</a>
        <a href="/about/history">History</a></body></html>""",
    "http://example.com/blog": """
        <html><head><title>Blog</title></head><body>
        <p>Blog posts</p></body></html>""",
    "http://example.com/about/history": """
        <html><head><title>History</title></head><body>
        <p>Our history</p></body></html>""",
    "http://other.com/external": """
        <html><head><title>External</title></head><body>
        <p>Elsewhere</p></body></html>""",
}


def fake_fetch(url):
    return PAGES.get(url)


def run_crawl(**kwargs):
    kwargs.setdefault("fetch", fake_fetch)
    kwargs.setdefault("can_fetch", lambda url: True)
    kwargs.setdefault("delay", 0)
    return crawl("http://example.com/", **kwargs)


class TestCrawler(unittest.TestCase):
    def test_same_domain_and_dedupe(self):
        pages = run_crawl(max_pages=20, max_depth=3)
        urls = [p.url for p in pages]
        self.assertEqual(len(urls), 4)               # external excluded
        self.assertEqual(len(urls), len(set(urls)))  # no duplicates
        self.assertNotIn("http://other.com/external", urls)

    def test_max_pages_limit(self):
        pages = run_crawl(max_pages=2, max_depth=3)
        self.assertEqual(len(pages), 2)
        self.assertEqual(pages[0].url, "http://example.com/")  # BFS: seed first

    def test_max_depth_limit(self):
        pages = run_crawl(max_pages=20, max_depth=1)
        urls = {p.url for p in pages}
        self.assertIn("http://example.com/about", urls)
        self.assertNotIn("http://example.com/about/history", urls)

    def test_robots_disallowed_pages_skipped(self):
        pages = run_crawl(max_pages=20, max_depth=3,
                          can_fetch=lambda url: "/blog" not in url)
        self.assertNotIn("http://example.com/blog", [p.url for p in pages])

    def test_cross_domain_when_allowed(self):
        pages = run_crawl(max_pages=20, max_depth=1, same_domain=False)
        self.assertIn("http://other.com/external", [p.url for p in pages])

    def test_invalid_seed_raises(self):
        with self.assertRaises(ValueError):
            crawl("not a url", fetch=fake_fetch, can_fetch=lambda u: True)


class TestParsing(unittest.TestCase):
    def test_title_text_and_script_excluded(self):
        page = parse_html(PAGES["http://example.com/"], "http://example.com/")
        self.assertEqual(page.title, "Home")
        self.assertIn("Welcome home", page.text)
        self.assertNotIn("secret", page.text)

    def test_normalize_url(self):
        self.assertEqual(normalize_url("HTTP://Example.COM/a#frag"),
                         "http://example.com/a")
        self.assertIsNone(normalize_url("mailto:someone@example.com"))
        self.assertIsNone(normalize_url("javascript:void(0)"))


if __name__ == "__main__":
    unittest.main()
