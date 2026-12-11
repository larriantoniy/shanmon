"""HISTORICAL built HTML comparison, not the active SEO regression gate.
Requires --baseline pointing to the archived before-ui-ux homepage HTML.
Its old sitemap order/internal-edge criteria may fail after authorized SEO edits.
Parses markup, never executes scripts/forms.
"""
import argparse
import hashlib
import http.server
import json
import pathlib
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from functools import partial
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--baseline", required=True, type=pathlib.Path,
                    help="Archived before-ui-ux homepage index.html (not an analytics export)")
args = parser.parse_args()
if not args.baseline.is_file():
    parser.error("Historical homepage snapshot missing; supply --baseline /path/to/archived/index.html. Use seo-growth-check.py for the active gate.")
OUT = ROOT / "reports/browser-qa/after-built-smoke.json"
PATHS = ["/", "/lizing/", "/harakteristiki/", "/shanmon-388/", "/zapchasti-shanmon/"]
PRODUCTION = "https://shanmon74.ru"


class HTML(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.assets, self.ids = [], [], set()
        self.canonical, self.robots, self.h1 = None, None, 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag == "meta" and a.get("name") == "robots":
            self.robots = a.get("content")
        if tag == "h1":
            self.h1 += 1
        if tag in ["script", "img"] and a.get("src"):
            self.assets.append(a["src"])
        if tag == "link" and a.get("rel") in ["stylesheet", "icon", "modulepreload"]:
            self.assets.append(a["href"])


def internal(base, ref):
    url = urllib.parse.urlsplit(urllib.parse.urljoin(PRODUCTION + base, ref))
    if url.scheme in ["http", "https"] and url.netloc == "shanmon74.ru":
        return url.path or "/", urllib.parse.unquote(url.fragment)
    return None


def edges(pages):
    return sorted({(source, *target) for source, doc in pages.items()
                   for ref in doc.links if (target := internal(source, ref))})


def source_file(route):
    return ROOT / route.strip("/") / "index.html"


files = [ROOT / f for f in ["index.html", "styles.css", "app.js", "vite.config.js",
                           "public/robots.txt", "public/sitemap.xml"]]
files += [source_file(route) for route in PATHS[1:]]


def hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


checks = []


def check(name, passed, evidence=None):
    checks.append(dict(name=name, passed=bool(passed), evidence=evidence))


before = hashes()
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT / "dist")))
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
origin = f"http://127.0.0.1:{server.server_port}"


def get(route):
    # Never derive network host from document/canonical/sitemap contents.
    assert route.startswith("/") and not route.startswith("//")
    request = urllib.request.Request(origin + route)
    with urllib.request.urlopen(request, timeout=5) as response:
        assert urllib.parse.urlsplit(response.url).netloc == urllib.parse.urlsplit(origin).netloc
        return response.status, response.headers.get_content_type(), response.read()


try:
    docs = {}
    for route in PATHS:
        status, content_type, body = get(route)
        doc = HTML(body.decode())
        docs[route] = doc
        check(f"{route} built page identity", status == 200 and content_type == "text/html"
              and doc.h1 == 1 and doc.canonical == PRODUCTION + route,
              dict(status=status, content_type=content_type, canonical=doc.canonical, h1=doc.h1))
        check(f"{route} robots meta preserved", doc.robots == "index, follow, max-image-preview:large", doc.robots)
    for route, expected_type in [("/robots.txt", "text/plain"), ("/sitemap.xml", "application/xml")]:
        status, content_type, body = get(route)
        check(f"{route} exact built/public bytes", status == 200 and
              body == (ROOT / "public" / route[1:]).read_bytes(), dict(status=status, content_type=content_type))
    _, _, sitemap = get("/sitemap.xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    xml = ET.fromstring(sitemap)
    locs = [n.text for n in xml.findall("s:url/s:loc", ns)]
    check("five sitemap URLs preserved", locs == [PRODUCTION + p for p in PATHS], locs)
    check("unverified homepage lastmod omitted", xml.find("s:url/s:lastmod", ns) is None)
    _, _, robots = get("/robots.txt")
    check("robots allows root and declares sitemap", b"Allow: /" in robots and
          b"Sitemap: https://shanmon74.ru/sitemap.xml" in robots, robots.decode())
    current_edges = edges(docs)
    previous_docs = {p: HTML(source_file(p).read_text()) for p in PATHS}
    previous_docs["/"] = HTML(args.baseline.read_text())
    original_edges = edges(previous_docs)
    check("all original internal edges persist", set(original_edges) <= set(current_edges),
          dict(before=len(original_edges), after=len(current_edges),
               missing=sorted(set(original_edges) - set(current_edges))))
    for source, target, fragment in current_edges:
        status, content_type, body = get(target)
        target_doc = HTML(body.decode())
        check(f"edge {source} -> {target}#{fragment}", status == 200 and
              content_type == "text/html" and (not fragment or fragment in target_doc.ids))
    assets = sorted({target[0] for source, doc in docs.items() for ref in doc.assets
                     if (target := internal(source, ref))})
    for asset in assets:
        status, content_type, _ = get(asset)
        check(f"built asset {asset}", status == 200 and content_type != "text/html",
              dict(status=status, content_type=content_type))
    check("source unchanged by build smoke", before == hashes())
    result = dict(origin=origin, hashes_before=before, hashes_after=hashes(), checks=checks,
                  original_edges=original_edges, current_edges=current_edges, assets=assets)
finally:
    server.shutdown()
    server.server_close()
result["summary"] = dict(passed=sum(c["passed"] for c in checks), failed=sum(not c["passed"] for c in checks))
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False))
print(json.dumps(dict(output=str(OUT), summary=result["summary"], original_edges=len(original_edges),
                      current_edges=len(current_edges), assets=len(assets)), indent=2))
raise SystemExit(1 if result["summary"]["failed"] else 0)
