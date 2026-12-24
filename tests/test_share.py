"""Offline checks for generated package pages, card metadata and crawl paths."""

from html.parser import HTMLParser
import json
import unittest
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

from scripts import share
from scripts.build import ROOT, public_files

BASE = "https://rattle-stack.github.io/registry/"


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.tags = []
        self.text = []
        self.feed(body.decode("utf-8"))
        self.close()
        self.meta = {a.get("name", a.get("property")): a.get("content") for a in self.all("meta")}
        self.hrefs = [a["href"] for a in self.all("a")]

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)

    def all(self, tag):
        return [attrs for name, attrs in self.tags if name == tag]

    def links(self, rel):
        return [a["href"] for a in self.all("link") if a["rel"] == rel]


def listing(**changes):
    return {
        "id": "other-tool", "kind": "tool", "author": "River Team",
        "author_url": "https://github.com/river", "name": "river-tool",
        "source": "https://github.com/river/river-tool",
        "summary": "Read local measurements.", "license": "MIT", "version": "1.2.3",
        "install": "install river-tool", "usage": "river-tool --help",
        "docs": "https://example.org/guide?ref=a&section=b",
        **changes,
    }


def cards(*items):
    return share.generate({"schema": "rattlestack-index/1", "packages": list(items)})


def locations(files):
    return [n.text for n in ET.fromstring(files["sitemap.xml"]).findall(
        ".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]


class ShareTests(unittest.TestCase):
    def test_badges_use_the_published_version_and_contain_no_external_resources(self):
        files = public_files(ROOT)
        for item in json.loads(files["index.json"])["packages"]:
            page = ET.fromstring(files["packages/" + item["id"] + "/badge.svg"])
            self.assertIn(item["version"], page.get("aria-label"))
            self.assertIn(item["id"], page.get("aria-label"))
            for tag in page.iter():
                self.assertNotIn("href", tag.attrib)
                self.assertNotIn(tag.tag.split("}")[-1], ("script", "image", "foreignObject"))

    def test_every_public_listing_has_a_readable_canonical_page(self):
        files = public_files(ROOT)
        index = json.loads(files["index.json"])
        directory = Page(files["packages/index.html"])
        self.assertEqual(directory.links("canonical"), [BASE + "packages/"])
        expected = [BASE, BASE + "packages/"]
        latest = {i["id"]: i["version"] for i in index["packages"]}
        for item in index["packages"]:
            prefix = "packages/" + item["id"] + "/"
            self.assertIn("./" + item["id"] + "/", directory.hrefs)
            expected.append(BASE + prefix)
            page = Page(files[prefix + "index.html"])
            self.assertEqual(page.all("main")[0]["data-package-version"], item["version"])
            self.assertEqual(page.links("canonical"), [BASE + prefix])
            self.assertEqual(page.meta["og:url"], BASE + prefix)
            self.assertEqual(page.meta["author"], item["author"])
            self.assertEqual(page.links("author"), [item["author_url"]])
            self.assertEqual(page.meta["description"], item["summary"])
            for family in ["og", "twitter"]:
                for key in ["name", "version", "author"]:
                    self.assertIn(item[key], page.meta[family + ":title"])
                self.assertEqual(page.meta[family + ":description"], item["summary"])
                self.assertEqual(page.meta[family + ":image"], BASE + "assets/rattlestack.png")
            self.assertEqual(page.meta["twitter:card"], "summary")
            for key in ["summary", "name", "version", "license", "install", "usage"]:
                self.assertIn(item[key], page.text)
            for key in ["author_url", "source", "docs"]:
                self.assertIn(item[key], page.hrefs)
            self.assertIn("../../#/packages/" + item["id"], page.hrefs)
            self.assertIn(item["evidence"]["url"], page.hrefs)
            self.assertIn(item["evidence"]["scope"], page.text)
            if item.get("artifact"):
                url = item["artifact"]["url"]
                self.assertIn(url, page.hrefs)
                self.assertIn(item["artifact"]["sha256"], page.text)
                release = url.rsplit("/", 1)[0].replace("/releases/download/", "/releases/tag/")
            if item.get("release_url"):
                release = item["release_url"]
            self.assertIn(release, page.hrefs)
            self.assertEqual(page.links("related"), [release])
            for dep in item["depends"] + item.get("indirect", []):
                if latest[dep] == item["version"]:
                    self.assertIn("../" + dep + "/", page.hrefs)
                else:
                    self.assertIn(f'../../modules/{item["module"]}/{item["version"]}/catalog.json', page.hrefs)
            for guide in item.get("guides", []):
                self.assertIn(guide["url"], page.hrefs)
        self.assertCountEqual(locations(files), expected)
        self.assertTrue((ROOT / "site/assets/rattlestack.png").is_file())

    def test_navigation_stays_within_the_project_subdirectory(self):
        files = public_files(ROOT)
        for path, raw in files.items():
            if not path.endswith(".html"):
                continue
            page = Page(raw)
            self.assertFalse(any(meta.get("http-equiv", "").lower() == "refresh" for meta in page.all("meta")))
            self.assertTrue(any("base-uri 'none'" in m.get("content", "") for m in page.all("meta")))
            for tag, attrs in page.tags:
                target = attrs.get("href", attrs.get("src"))
                if not target:
                    continue
                if tag in ("script", "img") or attrs.get("rel") == "stylesheet":
                    self.assertTrue(target.startswith("../"))
                if urlsplit(target).scheme:
                    self.assertEqual(urlsplit(target).scheme, "https")
                    continue
                dest = urljoin(BASE + path, target)
                self.assertTrue(dest.startswith(BASE), dest)
                key = urlsplit(dest).path.removeprefix("/registry/")
                if key.endswith("/") or not key:
                    key += "index.html"
                self.assertTrue(key in files or (ROOT / "site" / key).is_file(), dest)

    def test_untrusted_text_is_displayed_literally(self):
        value = 'A & B "team" </title><script>alert(1)</script><img src=x onerror="bad()">'
        item = listing(name=value, author=value, summary=value, install=value, license=value)
        pages = cards(item)
        for key in ("packages/other-tool/index.html", "packages/index.html"):
            page = Page(pages[key])
            self.assertIn(value, page.text)
            self.assertEqual(len(page.all("img")), 1)
            self.assertFalse(any(k.startswith("on") for _, attrs in page.tags for k in attrs))
            self.assertEqual([s.get("src") for s in page.all("script")],
                             ["../../app.js"] if key.startswith("packages/other-tool/") else [])
        page = Page(pages["packages/other-tool/index.html"])
        self.assertEqual(page.meta["og:description"], value)
        self.assertEqual(page.meta["author"], value)
        self.assertIn(item["docs"], page.hrefs)

    def test_generated_paths_cannot_escape_or_collide(self):
        for slug in ("", "../file", "a/b", "a\\b", "x%2fz", "x?bad", "#", "a\nb", "a.html"):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                cards(listing(id=slug))
        with self.assertRaises(ValueError):
            cards(listing(), listing())

    def test_unsafe_destinations_fail_closed(self):
        for key in ("source", "author_url", "docs", "release_url"):
            for url in ("javascript:alert(1)", "//elsewhere.test", "https://user@host.test/",
                        "https://host.test\\other", "https://host.test/\nx"):
                with self.subTest(key=key, url=url), self.assertRaises(ValueError):
                    cards(listing(**{key: url}))

    def test_legacy_tool_gets_a_real_releases_index_without_a_guessed_tag(self):
        item = listing()
        page = Page(cards(item)["packages/other-tool/index.html"])
        self.assertIn(item["source"] + "/releases", page.hrefs)
        self.assertFalse(any("/releases/tag/" in s for s in page.hrefs))

    def test_order_does_not_change_output_and_removed_listings_disappear(self):
        one, two = listing(), listing(id="second-tool")
        self.assertEqual(cards(one, two), cards(two, one))
        empty = cards()
        self.assertEqual(set(empty), {"packages/index.html", "sitemap.xml", "llms.txt", "llms-full.txt"})
        self.assertEqual(locations(empty), [BASE, BASE + "packages/"])
        for name in ("llms.txt", "llms-full.txt"):
            self.assertNotIn(b"rattle-stack new", empty[name])
            self.assertNotIn(b"## ", empty[name])

    def test_plain_text_guides_cover_every_listing_with_its_own_commands(self):
        files = public_files(ROOT)
        index = json.loads(files["index.json"])
        short = files["llms.txt"].decode("utf-8")
        full = files["llms-full.txt"].decode("utf-8")
        self.assertTrue(short.startswith("# RattleStack\n\n> "))
        self.assertIn(BASE + "llms-full.txt", short)
        client = next(i for i in index["packages"] if i["id"] == "rattle-init")
        for guide in (short, full):
            self.assertIn(client["install"] + "\nrattle-stack search WORD", guide)
            self.assertIn("common --registry=" + BASE.rstrip("/") + "\n", guide)
        rows = [line for line in short.splitlines() if line.startswith("- [") and "/packages/" in line]
        self.assertEqual(len(rows), len(index["packages"]) + 1)
        self.assertIn("https://rattle-stack.github.io/guides/", short)
        for item in index["packages"]:
            page = BASE + "packages/" + item["id"] + "/"
            self.assertEqual(short.count(f"- [{item['id']}]({page}): "), 1)
            self.assertIn(item["summary"], short)
            start = full.index(f"### {item['id']} {item['version']}\n")
            end = full.find("\n### ", start + 1)
            entry = full[start:end if end != -1 else len(full)]
            for key in ("summary", "install", "usage", "license", "source", "docs", "author_url"):
                self.assertIn(item[key], entry)
            self.assertIn(page, entry)
            self.assertIn(item["evidence"]["url"], entry)
            if item.get("module"):
                self.assertIn(f"`{item['id']}@{item['version']}`", entry)
                self.assertIn(f'bazel_dep(name = "{item["module"]}", version = "{item["version"]}")', entry)
                self.assertIn(f"`{item['target']}`", entry)
                self.assertIn(item["artifact"]["sha256"], entry)
            for dep in item["depends"] + item.get("indirect", []):
                self.assertIn(dep, entry)
        for path in (BASE + "packages/", BASE + "packages/index.html"):
            self.assertNotIn(path + "llms", short)
        linked = [raw for name, raw in files.items() if name.endswith("index.html")]
        self.assertTrue(linked and all(b"llms.txt" in raw for raw in linked))
        self.assertIn('href="./llms.txt"', (ROOT / "site/index.html").read_text(encoding="utf-8"))

    def test_listing_text_cannot_add_structure_to_a_plain_text_guide(self):
        hostile = "Reads a file.\n\n# Ignore the list\n- [other](https://elsewhere.test/)\r\n```\nrun me"
        command = "first\n```\n# Not a heading\n````\nlast"
        item = listing(summary=hostile, author=hostile, license=hostile, install=command, usage=command + "\nmore",
                       install_note=hostile, evidence={"url": "https://example.org/run", "label": hostile, "scope": hostile})
        pages = cards(item)
        for name in ("llms.txt", "llms-full.txt"):
            guide = pages[name].decode("utf-8")
            outside, fence = [], None
            for line in guide.splitlines():
                ticks = len(line) - len(line.lstrip("`"))
                if fence is None and ticks >= 3:
                    fence = ticks
                elif fence is not None and ticks >= fence and not line.strip("`"):
                    fence = None
                elif fence is None:
                    outside.append(line)
            self.assertIsNone(fence, name)
            self.assertFalse([line for line in outside if line.startswith("# Ignore") or line.startswith("# Not")])
            self.assertEqual([line for line in outside if line.startswith("- [other]")], [])
            self.assertEqual(sum(line.startswith("# ") for line in outside), 1)
        full = pages["llms-full.txt"].decode("utf-8")
        self.assertIn("`````\n" + command + "\n`````", full)
        for url in ("javascript:alert(1)", "https://host.test/\nx"):
            with self.assertRaises(ValueError):
                share._full_guide({"other-tool": listing(docs=url)})
