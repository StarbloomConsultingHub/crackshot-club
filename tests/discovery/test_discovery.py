"""Check the shipped discovery files without a build, network, or credentials."""

import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET


SITE = Path(__file__).resolve().parents[2] / "site"
ORIGIN = "https://22crackshot.com"
PLAY_URLS = {ORIGIN + "/games/crackshot", ORIGIN + "/games/gallery"}


class Head(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.canonicals = []
        self.titles = []
        self.structured = []
        self.capture = None
        self.buffer = ""
        self.feed(text.split("</head>", 1)[0])

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            key = (attrs.get("name") or attrs.get("property") or "").lower()
            self.meta.setdefault(key, []).append(attrs.get("content", ""))
        elif tag == "link" and attrs.get("rel") == "canonical":
            self.canonicals.append(attrs.get("href"))
        elif tag == "title" or (
            tag == "script" and attrs.get("type") == "application/ld+json"
        ):
            self.capture, self.buffer = tag, ""

    def handle_data(self, data):
        if self.capture:
            self.buffer += data

    def handle_endtag(self, tag):
        if tag == self.capture:
            if tag == "title":
                self.titles.append(self.buffer)
            else:
                self.structured.append(json.loads(self.buffer))
            self.capture = None


def canonical_for(path):
    relative = path.relative_to(SITE).as_posix()
    if relative == "index.html":
        return ORIGIN + "/"
    if relative.endswith("/index.html"):
        return ORIGIN + "/" + relative.removesuffix("/index.html")
    return ORIGIN + "/" + relative.removesuffix(".html")


def source_matches(source, path):
    """Only model the static and suffix-wildcard route forms used here."""
    if source.endswith("/:path*"):
        prefix = source.removesuffix("/:path*")
        if not re.fullmatch(r"[\w/.-]*", prefix):
            raise AssertionError(f"Unsupported route source: {source}")
        return path == prefix or path.startswith(prefix + "/")
    if source.endswith("(.*)"):
        prefix = source.removesuffix("(.*)")
        if not re.fullmatch(r"[\w/.-]+", prefix):
            raise AssertionError(f"Unsupported route source: {source}")
        return path.startswith(prefix)
    if not re.fullmatch(r"[\w/.-]+", source):
        raise AssertionError(f"Unsupported route source: {source}")
    return path == source


def host_matches(condition, host):
    if set(condition) != {"type", "value"} or condition["type"] != "host":
        raise AssertionError(f"Unsupported header condition: {condition}")
    value = condition["value"]
    if isinstance(value, dict) and set(value) == {"eq"}:
        return host == value["eq"]
    if isinstance(value, str):
        return re.fullmatch(value, host) is not None
    raise AssertionError(f"Unsupported host comparison: {value}")


def robots_headers(config, host, path):
    """Evaluate all matching rules; a conflicting positive rule cannot hide noindex.

    This checks repository policy, not Vercel's edge implementation. Preview
    response headers are also verified separately before release.
    """
    values = []
    for rule in config["headers"]:
        if set(rule) - {"source", "has", "missing", "headers"}:
            raise AssertionError(f"Unsupported header rule: {rule}")
        if not source_matches(rule["source"], path):
            continue
        if not all(host_matches(c, host) for c in rule.get("has", [])):
            continue
        if not all(not host_matches(c, host) for c in rule.get("missing", [])):
            continue
        values.extend(
            header["value"].lower()
            for header in rule["headers"]
            if header["key"].lower() == "x-robots-tag"
        )
    return ",".join(values)


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {
            path: Head(path.read_text())
            for path in SITE.rglob("*.html")
            if "node_modules" not in path.parts
        }
        cls.public = {p: h for p, h in cls.pages.items() if p != SITE / "404.html"}
        cls.urls = {canonical_for(path) for path in cls.public}
        # Fresh game visits redirect to the arcade's age gate. Advertise that
        # stable entry page while retaining each game's own canonical metadata.
        cls.discovery_urls = cls.urls - PLAY_URLS
        cls.config = json.loads((SITE / "vercel.json").read_text())

    def test_public_metadata_and_structured_data(self):
        titles, descriptions = [], []
        for path, head in self.public.items():
            with self.subTest(page=path.relative_to(SITE)):
                url = canonical_for(path)
                self.assertEqual(head.canonicals, [url])
                self.assertEqual(head.meta.get("og:url"), [url])
                self.assertEqual(head.meta.get("og:site_name"), ["22 Crack Shot"])
                self.assertEqual(len(head.titles), 1)
                self.assertTrue(head.titles[0].strip())
                self.assertEqual(len(head.meta.get("description", [])), 1)
                self.assertTrue(head.meta["description"][0].strip())
                titles.extend(head.titles)
                descriptions.extend(head.meta["description"])
                self.assertEqual(len(head.structured), 1)
                data = head.structured[0]
                self.assertEqual(data["@context"], "https://schema.org")
                graph = data.get("@graph", [data])
                pages = [n for n in graph if n.get("@type") in ("WebPage", "CollectionPage")]
                self.assertEqual(len(pages), 1)
                self.assertEqual(pages[0]["url"], url)
                self.assertEqual(pages[0]["name"], head.titles[0])
                self.assertEqual(pages[0]["description"], head.meta["description"][0])
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(len(descriptions), len(set(descriptions)))

    def test_error_page_and_content_rating(self):
        for path, head in self.pages.items():
            with self.subTest(page=path.relative_to(SITE)):
                self.assertNotIn("adult", [v.lower() for v in head.meta.get("rating", [])])
                directives = ",".join(
                    value.lower()
                    for name in ("robots", "googlebot", "bingbot")
                    for value in head.meta.get(name, [])
                )
                if path == SITE / "404.html":
                    self.assertIn("noindex", directives)
                    self.assertEqual(head.canonicals, [])
                else:
                    self.assertNotRegex(directives, r"\b(noindex|none)\b")

    def test_social_images_are_absolute_and_exist(self):
        for path, head in self.pages.items():
            with self.subTest(page=path.relative_to(SITE)):
                images = head.meta.get("og:image", [])
                self.assertEqual(len(images), 1)
                parsed = urlparse(images[0])
                self.assertEqual((parsed.scheme, parsed.netloc), ("https", "22crackshot.com"))
                self.assertTrue((SITE / parsed.path.lstrip("/")).is_file())

    def test_sitemap_matches_public_entry_pages(self):
        root = ET.parse(SITE / "sitemap.xml").getroot()
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        self.assertEqual(root.tag, ns + "urlset")
        urls = [node.text for node in root.findall(ns + "url/" + ns + "loc")]
        self.assertEqual(set(urls), self.discovery_urls)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertNotIn(ORIGIN + "/404", urls)
        self.assertFalse(set(urls) & PLAY_URLS)
        self.assertFalse(any(urlparse(url).path.startswith("/api/") for url in urls))
        for redirect in self.config.get("redirects", []):
            if ":" not in redirect["source"] and "(" not in redirect["source"]:
                self.assertNotIn(ORIGIN + redirect["source"], urls)

    def test_robots_permissions_and_sitemap(self):
        robots = RobotFileParser()
        robots.parse((SITE / "robots.txt").read_text().splitlines())
        self.assertEqual(robots.site_maps(), [ORIGIN + "/sitemap.xml"])
        for bot in ("Googlebot", "bingbot", "OAI-SearchBot", "ChatGPT-User"):
            for url in self.urls | {ORIGIN + "/robots.txt", ORIGIN + "/llms.txt", ORIGIN + "/sitemap.xml"}:
                with self.subTest(bot=bot, url=url):
                    self.assertTrue(robots.can_fetch(bot, url))
            for path in ("/api/club", "/api/club?action=session", "/api/future-handler"):
                with self.subTest(bot=bot, path=path):
                    self.assertFalse(robots.can_fetch(bot, ORIGIN + path))

    def test_llms_links_use_existing_canonical_resources(self):
        text = (SITE / "llms.txt").read_text()
        self.assertTrue(text.startswith("# 22 Crack Shot\n"))
        links = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
        self.assertTrue(links)
        local_pages = set()
        for link in links:
            with self.subTest(link=link):
                parsed = urlparse(link)
                self.assertEqual(parsed.scheme, "https")
                if parsed.netloc == "22crackshot.com":
                    self.assertFalse(parsed.query or parsed.fragment)
                    if link in self.urls:
                        local_pages.add(link)
                    else:
                        self.assertTrue((SITE / parsed.path.lstrip("/")).is_file())
                        self.assertNotIn(parsed.path, ("/404.html", "/404"))
                        self.assertFalse(parsed.path.endswith(".html"))
                else:
                    self.assertNotIn("22crackshot", parsed.netloc)
        self.assertEqual(local_pages, self.discovery_urls)

    def test_production_and_preview_header_policy(self):
        paths = [urlparse(url).path for url in self.urls]
        paths += ["/robots.txt", "/sitemap.xml", "/llms.txt", "/assets/icon-512.png"]
        for path in paths:
            with self.subTest(host="22crackshot.com", path=path):
                self.assertNotRegex(robots_headers(self.config, "22crackshot.com", path), r"\b(noindex|none)\b")
        for host in (
            "crackshot-club-test.vercel.app", "crackshot-club.vercel.app",
            "staging.22crackshot.com", "www.22crackshot.com",
            "22crackshot.com.example.net", "22crackshotXcom", "localhost",
        ):
            for path in paths:
                with self.subTest(host=host, path=path):
                    self.assertIn("noindex", robots_headers(self.config, host, path))
        for host in ("22crackshot.com", "crackshot-club-test.vercel.app"):
            for path in ("/api/club", "/api/future-handler"):
                with self.subTest(host=host, path=path):
                    self.assertIn("noindex", robots_headers(self.config, host, path))


if __name__ == "__main__":
    unittest.main()
