#!/usr/bin/env python3
"""Check the tracked site offline. This models policy, not Cloudflare's live responses."""
from collections import defaultdict
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

from sync_vendor import RELEASES, release_url

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://semiconfab.org/"
PUBLIC_DATA = {
    # Published topic packs, including the machine-readable operations index.
    "data/fab-apc-yield-metrology.json", "data/fab-data-layer.json",
    "data/fab-mes.json", "data/fab-operations.json",
    # Frozen public snapshot and display BOM, not an API for new estimates.
    "data/price_estimates.json", "data/twin_bom_costs.json",
}
REPO_DATA = {
    "data/README.md", "data/osat-86-ground-truth.json",
    "data/semiconductor_equipment_database.json", "data/semiconductor_equipment_database.csv",
}
PUBLIC_DOCS = {
    "benchmark.md", "data-standard.md", "verification.md", "MIMAC-2026-SPEC-v1.0.md",
}
INTERNAL = {
    "ASSUMPTIONS.md", "CLEANUP-REPORT.md", "DEPLOYMENT.md", "TWIN-DATA-MAP.md",
    "SUBMISSION.md", "package.json", "package-lock.json", "wrangler.toml",
    "eslint.config.mjs", ".pagesignore",
}
REQUIRED = {
    "index.html", "404.html", "benchmark.html", "data-standard.html", "licensing.html",
    "semiconductor-fab.html", "sitemap.xml",
    "twin.html", "twin-osat.html", "twin/layout-schema.json", "twin/layout-default.json",
    "schema.json", "schema/equipment/1.0/schema.json", "vendor/schema/schema.json",
    "benchmark/pyodide-worker.js", "benchmark/pyodide-demo.js", "benchmark/routes.json",
    "benchmark/vendor/simpy-4.1.1-py3-none-any.whl", "vendor/mimac2026/data/routes.json",
    "vendor/mimac2026/mimac2026/data/fab_config.json", "catalog.json",
    "js/price-estimates-fallback.js", "js/price-rules.js", "js/site-nav.js",
} | {f"vendor/mimac2026/mimac2026/_engine/{mod}.py" for mod in
     ("__init__", "baselines", "events", "gym_api", "metrics", "model", "sim")}
REMOVED = ("/".join(("tools", "validator")), "/".join(("benchmark", "simulator")))


def tracked(*options):
    raw = subprocess.check_output(["git", "ls-files", "-z", "--cached", *options], cwd=ROOT)
    return set(raw.decode().split("\0")) - {""}


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.anchors = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.anchors.add(attrs["id"])
        if tag == "a" and attrs.get("name"):
            self.anchors.add(attrs["name"])
        self.links.extend(attrs[k] for k in ("href", "src", "action", "poster") if attrs.get(k))
        if attrs.get("srcset") and "data:" not in attrs["srcset"]:
            self.links.extend(s.split()[0] for s in attrs["srcset"].split(",") if s.strip())
        if tag == "meta":
            if attrs.get("property") in ("og:url", "og:image") or attrs.get("name") == "twitter:image":
                self.links.append(attrs["content"])
            if attrs.get("http-equiv", "").lower() == "refresh":
                self.links.append(re.split("url=", attrs["content"], flags=re.I)[-1].strip())


def links_for(path, text, anchors):
    if path.endswith(".html"):
        doc = Document()
        doc.feed(text)
        anchors[path] = doc.anchors | set(re.findall(r"""<marker\s+id=["']([^"']+)["']""", text))
        yield from doc.links
    if path.endswith((".html", ".js")):
        yield from re.findall(r"""(?:fetch|new Worker)\(\s*["']([^"']+)["']""", text)
        # Templates, including the shared header and footer built in JavaScript.
        yield from re.findall(r"""\b(?:href|src)=["']([^"']+)["']""", text)
    if path.endswith((".css", ".html")):
        yield from re.findall(r"""url\(\s*["']?([^()'"\s]+)["']?\s*\)""", text)
    if path.endswith(".md"):
        yield from re.findall(r"\]\(([^)\s]+)", text)
    if path in PUBLIC_DATA and path.startswith("data/fab-"):
        json.loads(text)
        yield from re.findall(r'"(?:href|link)"\s*:\s*"([^"]+)"', text)
    if path == "sitemap.xml":
        for node in ElementTree.fromstring(text).iter():
            if node.tag.endswith("}loc") and node.text:
                yield node.text.strip()
            if "href" in node.attrib:
                yield node.attrib["href"]
    if path in ("llms.txt", "llms-full.txt", "robots.txt"):
        yield from re.findall(r"https://semiconfab\.org/[a-zA-Z0-9_./-]*[a-zA-Z0-9_/]", text)


def check():
    files = tracked()
    # Read the same ignore file Git-style; a live preview remains mandatory.
    hidden = tracked("--ignored", "--exclude-from=.pagesignore")
    public = files - hidden - {"_headers", "_redirects"}
    errors = []
    actual_data = {p for p in files if p.startswith("data/")}
    if actual_data != PUBLIC_DATA | REPO_DATA:
        errors.append("Review all data/ additions or removals before changing the allowlist.")
    restricted = INTERNAL | REPO_DATA | {p for p in files if p.startswith(
        ("scripts/", "tests/", "tools/", ".github/", "output/", "backups/"))}
    for path in sorted(restricted & public):
        errors.append(f"Should be excluded by .pagesignore: {path}")
    for path in sorted((PUBLIC_DATA | PUBLIC_DOCS | REQUIRED) - public):
        errors.append(f"Missing or excluded required file: {path}")
    for path in sorted(files):
        file = ROOT / path
        if file.is_symlink() or not file.is_file():
            errors.append(f"Not a regular file: {path}")
            continue
        if any(path.startswith(d + "/") for d in REMOVED):
            errors.append(f"Retired path reintroduced: {path}")
        if path != "CHANGELOG.md":
            raw = file.read_bytes()
            if any(d.encode() in raw for d in REMOVED):
                errors.append(f"Reference to retired directory: {path}")

    redirects = {}
    for line in (ROOT / "_redirects").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        src, dest, *_ = line.split()
        redirects[src] = dest

    anchors = {}
    references = defaultdict(set)
    for path in sorted(public):
        if path.endswith((".html", ".css", ".js")) or path in (
                PUBLIC_DOCS | PUBLIC_DATA | {"sitemap.xml", "robots.txt", "llms.txt", "llms-full.txt"}):
            references[path].update(links_for(path, (ROOT / path).read_text(), anchors))
    references["_redirects"].update(redirects.values())
    # Keep critical upstream destinations pinned even when running offline.
    for key, page in (("mimac2026", "benchmark.html"), ("schema", "data-standard.html")):
        release = RELEASES[key]
        repo = "https://github.com/" + release["repo"]
        tag = release["tag"]
        required = {repo, f"{repo}/releases/tag/{tag}", f"{repo}/blob/{tag}/CITATION.cff"}
        if not required <= references[page]:
            errors.append(f"{page}: missing upstream repository, release or citation link")
        if not all(repo in references[p] for p in ("licensing.html", "js/site-nav.js")):
            errors.append(f"Missing {key} repository link on licensing page or footer")
    source_zip = release_url(RELEASES["mimac2026"])
    if source_zip not in references["benchmark.html"] or source_zip not in redirects.values():
        errors.append("Simulator source ZIP link or historical redirect does not match the pin")
    if "/licensing" not in references["js/site-nav.js"]:
        errors.append("Shared footer is missing a licensing link")
    for path, other in (("twin.html", "twin-osat"), ("twin-osat.html", "twin")):
        if re.search(rf"""["'/]{other}(?:\.html)?(?:[?#/"']|$)""", (ROOT / path).read_text()):
            errors.append(f"{path}: forbidden direct cross-link to {other}")

    checked, external = set(), set()
    for source, links in references.items():
        # Classic scripts and topic packs are evaluated relative to a root page.
        base = "/" if source.endswith((".js", ".json")) else "/" + source
        for link in sorted(links):
            if not link or link.startswith(("data:", "mailto:", "tel:", "blob:")):
                continue
            if link.startswith(("$", "{", "javascript:")):
                continue
            parsed = urlsplit(urljoin(ORIGIN + base[1:], link))
            seen = set()
            while parsed.hostname in ("semiconfab.org", "www.semiconfab.org") and parsed.path in redirects:
                if parsed.path in seen:
                    errors.append(f"Redirect cycle: {source} -> {parsed.path}")
                    break
                seen.add(parsed.path)
                parsed = urlsplit(urljoin(ORIGIN, redirects[parsed.path]))
            if parsed.hostname not in ("semiconfab.org", "www.semiconfab.org"):
                external.add((parsed.hostname, parsed.path))
                continue
            target = unquote(parsed.path).lstrip("/")
            choices = [target, target + ".html", target.rstrip("/") + "/index.html"] if target else ["index.html"]
            matched = next((p for p in choices if p in public), None)
            if not matched:
                errors.append(f"{source}: unresolved or excluded /{target}")
                continue
            anchor = unquote(parsed.fragment)
            if anchor and matched in anchors and anchor not in anchors[matched]:
                errors.append(f"{source}: missing anchor in {matched}#{anchor}")
            checked.add((source, matched, anchor))
    print(f"{len(anchors)} HTML files, {len(checked)} distinct internal references, "
          f"{len(PUBLIC_DATA)} public data files, {len(hidden)} exclusions under modeled policy.")
    print(f"{len(external)} external links counted only. Verify the live Pages preview separately.")
    return sorted(set(errors))


if __name__ == "__main__":
    issues = check()
    if issues:
        sys.exit("\n".join(issues))
