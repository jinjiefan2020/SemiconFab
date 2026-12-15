"""The static builder may export only reviewed, tracked, regular Git files."""
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_pages as pages  # noqa: E402

POLICY = (ROOT / pages.ALLOWLIST).read_text(encoding="ascii")


def test_public_output_and_zip_are_exact_and_reproducible(tmp_path):
    files = pages.collect()
    assert list(files) == POLICY.splitlines()
    assert {p for p in files if p.startswith("data/")} == pages.PUBLIC_DATA
    assert not any(p.startswith(("tests/", "tools/", "scripts/", "output/")) for p in files)
    assert "benchmark/routes-v1.1.json" not in files
    assert b'href="/css/semicon-theme.css"' in files["404.html"]
    assert b'src="/js/site-nav.js"' in files["404.html"]
    assert not any(line.startswith(b"/*") for line in files["_redirects"].splitlines())
    digests = set()
    for name in ("first", "second"):
        out, archive = tmp_path / name, tmp_path / (name + ".zip")
        pages.build(files, out, archive)
        actual = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
        assert actual == set(files)
        with ZipFile(archive) as z:
            assert z.namelist() == list(files)
            for path in files:
                assert z.read(path) == (out / path).read_bytes() == (ROOT / path).read_bytes()
        digests.add(sha256(archive.read_bytes()).digest())
    assert len(digests) == 1


@pytest.mark.parametrize("bad", [
    "../x", "/x", "js/../x", "js//x", "js\\x", "js/%2e%2e/a", "js/*.js",
    ".env", "js/.draft", "index.html", "INDEX.html", "_worker.js", "scripts/x.py",
    "data/unreviewed.json", "package.json", "docs/page.html", "CONTRIBUTING.md",
])
def test_reject_unsafe_paths_and_collisions(bad):
    with pytest.raises(ValueError):
        pages.reviewed_paths("\n".join(sorted(POLICY.splitlines() + [bad])))


@pytest.mark.parametrize("required", ["404.html", "_headers", "_redirects", "schema.json"])
def test_public_controls_mandatory(required):
    with pytest.raises(ValueError):
        pages.reviewed_paths("\n".join(x for x in POLICY.splitlines() if x != required))


def stage(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True)


@pytest.fixture
def fixture_root(tmp_path):
    root = tmp_path / "fixture"
    root.mkdir()
    stage(root, "init", "-q")
    for path in POLICY.splitlines() + [".pagesignore", pages.ALLOWLIST]:
        dest = root / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes((ROOT / path).read_bytes() if path in {".pagesignore", pages.ALLOWLIST} else b"fixture")
    stage(root, "add", "-f", ".")
    return root


def test_unknown_assets_are_not_silently_published(fixture_root):
    root = fixture_root
    extra = "unexpected.html"
    (root / extra).write_text("fixture")
    assert extra not in pages.collect(root)
    stage(root, "add", extra)
    with pytest.raises(ValueError, match="unclassified"):
        pages.collect(root)


def test_modified_or_missing_inputs_fail_closed(fixture_root):
    home = fixture_root / "404.html"
    home.write_text("changed")
    with pytest.raises(ValueError, match="Unstaged"):
        pages.collect(fixture_root)
    home.unlink()
    with pytest.raises(FileNotFoundError):
        pages.collect(fixture_root)


def test_disallow_source_links_even_if_indexed(fixture_root, tmp_path):
    path = fixture_root / "404.html"
    path.unlink()
    target = tmp_path / "external"
    target.write_bytes(b"fixture")
    path.symlink_to(target)
    with pytest.raises(ValueError, match="Unsafe source"):
        pages.collect(fixture_root)
    stage(fixture_root, "add", "404.html")
    with pytest.raises(ValueError, match="symlink"):
        pages.collect(fixture_root)


def test_disallow_directory_links(fixture_root, tmp_path):
    path = fixture_root / "assets"
    path.rename(tmp_path / "other")
    path.symlink_to(tmp_path / "other", target_is_directory=True)
    with pytest.raises(ValueError, match="Unsafe source"):
        pages.collect(fixture_root)


def test_output_is_fresh_and_never_overlaid(tmp_path):
    old = tmp_path / "existing"
    old.mkdir()
    (old / "extra").write_bytes(b"keep")
    link = tmp_path / "link"
    link.symlink_to(old, target_is_directory=True)
    for out, archive in [(old, None), (link / "new", None), (tmp_path / "new", old / "extra")]:
        with pytest.raises(ValueError):
            pages.build(dict.fromkeys(POLICY.splitlines(), b"ok"), out, archive)
    assert (old / "extra").read_bytes() == b"keep"
    assert not (tmp_path / "new").exists()


def test_fab_guide_is_discoverable_in_filtered_build():
    from xml.etree import ElementTree
    from check_site import Document, ORIGIN

    files = pages.collect()
    route = "/semiconductor-fab"
    canonical = ORIGIN.rstrip("/") + route
    sitemap = ElementTree.fromstring(files["sitemap.xml"])
    assert [loc.text for loc in sitemap.findall(".//{*}loc")].count(canonical) == 1
    guide = files["semiconductor-fab.html"].decode()
    assert f'<link rel="canonical" href="{canonical}"' in guide
    assert canonical in files["llms.txt"].decode()
    assert guide.count("<h1>") == 1
    assert guide.count("<details>") == 6
    assert '/twin?modal=wafer' in guide
    assert b'modalParam === "wafer"' in files["twin.html"]

    doc = Document()
    doc.feed(guide)
    for page in ("index", "twin", "catalog-demo", "fab-operations", "fab-cost"):
        referrer = Document()
        referrer.feed(files[page + ".html"].decode())
        assert route in referrer.links, page
        assert ("/" if page == "index" else "/" + page) in doc.links
    nav = files["js/site-nav.js"].decode()
    for css_class in ("sc-dropdown-item", "sc-drawer-link"):
        assert f'href="{route}" class="{css_class}' in nav
    assert f'href="{route}"' in nav.split("function renderFooter(")[1].split("</footer>")[0]
    assert f'href="{route}"' in guide.split("<footer")[1].split("</footer>")[0]


def test_fab_guide_cutaway_and_cost_answer():
    from xml.etree import ElementTree

    guide = pages.collect()["semiconductor-fab.html"].decode()
    image = ElementTree.fromstring(guide[guide.index("<svg "):guide.index("</svg>") + 6])
    assert image.get("role") == "img" and image.get("aria-hidden") != "true"
    title = image.find("{*}title")
    assert title is not None and title.get("id") and title.get("id") == image.get("aria-labelledby")
    assert all(term in title.text.lower() for term in ("air filters", "cleanroom", "subfab"))
    faq = guide.split('<section id="faq"')[1].split("</section>")[0]
    assert faq.count('href="/fab-cost#node-h"') == 2
    assert "$375–500M" in faq and "3.75 亿至 5 亿美元" in faq


def test_fab_guide_examples_match_current_datasets():
    catalog = json.loads((ROOT / "catalog.json").read_bytes())
    osat = sum(item["category"].startswith("osat_") for item in catalog)
    guide = (ROOT / "semiconductor-fab.html").read_text()
    catalog_page = (ROOT / "catalog-demo.html").read_text()
    l1 = sum(item["conformance_level"] == "L1" for item in catalog)
    drafts = sum(item["conformance_level"] == "draft" for item in catalog)
    for key, count in (("total", len(catalog)), ("l1", l1), ("draft", drafts)):
        assert f'id="stat-{key}">{count}</strong>' in catalog_page
    categories = len({item["category"] for item in catalog})
    assert f"{len(catalog)} models across {categories} categories" in guide
    assert f"{len(catalog) - osat} in the FAB collection and {osat} in OSAT" in guide
    assert f"{l1} meet the " in guide and f"{drafts} are drafts" in guide
    routes = json.loads((ROOT / "benchmark/routes.json").read_bytes())["products"]
    a, b, c = (len(routes[product]["route"]) for product in "ABC")
    assert f"{a}, {b} and {c} steps" in guide
    visits = [step["step"] for step in routes["A"]["route"] if step["tool_group"] == "TG01_LITHO"]
    assert visits[:3] == [6, 14, 18] and "6, 14 and 18" in guide


class FAQMarkup(HTMLParser):
    """Read the shipped HTML, excluding UI numbers and the guide's Chinese spans."""

    def __init__(self):
        super().__init__()
        self.blocks, self.rows, self.robots, self.canonical = [], [], [], []
        self.in_faq = self.in_details = False
        self.capture = None
        self.hreflang = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name") == "robots":
            self.robots.append(attrs["content"])
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs["href"])
        if tag == "link" and "hreflang" in attrs:
            self.hreflang.append(attrs["hreflang"])
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.capture = tag
            self.blocks.append([])
        if tag == "section" and attrs.get("id") == "faq":
            self.in_faq = True
        if tag == "details" and self.in_faq:
            self.in_details = True
            self.rows.append([])
        if self.in_details and (attrs.get("lang") == "en" or attrs.get("data-i18n", "").startswith("faq_")):
            self.capture = tag
            self.rows[-1].append([])

    def handle_data(self, data):
        if self.capture == "script":
            self.blocks[-1].append(data)
        elif self.capture:
            self.rows[-1][-1].append(data)  # include links, emphasis and inline code

    def handle_endtag(self, tag):
        if tag == self.capture:
            self.capture = None
        if tag == "details":
            self.in_details = False
        if tag == "section":
            self.in_faq = False


@pytest.mark.parametrize("page,slug", [("index.html", ""), ("semiconductor-fab.html", "semiconductor-fab")])
def test_faq_matches_visible_english_in_filtered_build(page, slug):
    markup = FAQMarkup()
    markup.feed(pages.collect()[page].decode())
    markup.close()
    canonical = "https://semiconfab.org/" + slug
    assert markup.canonical == [canonical]
    assert markup.robots == ["index, follow, max-snippet:-1, max-image-preview:large, max-video-preview:-1"]
    assert markup.hreflang in ([], ["x-default"])
    nodes = []
    for block in markup.blocks:
        data = json.loads("".join(block))
        assert data["@context"] == "https://schema.org"
        nodes.extend(data.get("@graph", [data]))
    if page == "index.html":
        website, = (node for node in nodes if node["@type"] == "WebSite")
        assert website["inLanguage"] == ["en", "zh-CN"]

    faq, = (node for node in nodes if node["@type"] == "FAQPage")
    assert faq["@id"] == canonical + "#faq" and faq["inLanguage"] == "en"
    assert len(faq["mainEntity"]) == len(markup.rows) == 6
    for item, row in zip(faq["mainEntity"], markup.rows):
        question, answer = (" ".join("".join(parts).split()) for parts in row)
        assert question and answer
        assert item["@type"] == "Question" and item["name"] == question
        assert item["acceptedAnswer"]["@type"] == "Answer"
        assert item["acceptedAnswer"]["text"] == answer
