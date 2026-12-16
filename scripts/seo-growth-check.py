"""Offline SEO contract checks; standard library only, no HTTP/browser execution."""
import argparse
import hashlib
import json
import re
import struct
from collections import Counter, deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import xml.etree.ElementTree as ET

ORIGIN = "https://shanmon74.ru"
ROOT = Path(__file__).resolve().parents[1]
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


def norm(s):
    return " ".join(s.split())


class HTML(HTMLParser):
    def __init__(self, value):
        super().__init__(convert_charrefs=True)
        self.raw = value
        self.root = dict(tag="root", attrs={}, children=[])
        self.stack = [self.root]
        self.nodes = []
        self.feed(value)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = dict(tag=tag, attrs=dict(attrs), children=[], parent=self.stack[-1])
        self.stack[-1]["children"].append(node)
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack[-1]["tag"] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i]["tag"] == tag:
                self.stack = self.stack[:i]
                break

    def handle_data(self, value):
        self.stack[-1]["children"].append(value)

    def find(self, tag):
        return [n for n in self.nodes if n["tag"] == tag]


def hidden(n):
    a = n["attrs"]
    own = n["tag"] in {"head", "script", "style", "template", "noscript"} or "hidden" in a or a.get("aria-hidden") == "true" or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", a.get("style", ""), re.I)
    return bool(own or (n.get("parent") and hidden(n["parent"])))


def text(n):
    return "".join(c if isinstance(c, str) else text(c) for c in n["children"])


def visible_text(n):
    if hidden(n):
        return ""
    return "".join(c if isinstance(c, str) else visible_text(c) for c in n["children"])


def stable(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def app_integration_contract(app_bytes, expected_sha, gallery_exists):
    """Allow only the exact baseline app or one approved import + exact body."""
    prefix = b'import "./gallery.js";\n\n'
    exact = hashlib.sha256(app_bytes).hexdigest() == expected_sha
    body_exact = (app_bytes.startswith(prefix)
                  and hashlib.sha256(app_bytes[len(prefix):]).hexdigest() == expected_sha)
    return dict(passed=exact or (body_exact and gallery_exists),
                evidence=dict(originalAppBodyRetained=exact or body_exact,
                              authorizedGalleryImport=body_exact,
                              galleryModuleExists=gallery_exists,
                              expectedOriginalAppSHA256=expected_sha,
                              policy="Exact original app bytes, or exactly one approved gallery import prefix followed by those bytes."))


def contract(doc):
    keys = set("id name action method enctype type required value autocomplete pattern minlength maxlength multiple form formaction formmethod".split())
    return [dict(tag=n["tag"], attrs={k: v for k, v in n["attrs"].items() if k in keys})
            for n in doc.nodes if n["tag"] in {"form", "input", "select", "textarea", "option", "button"}]


def integrations(doc, built=False):
    # Vite replaces module entry URLs; source app.js is checked independently.
    return [dict(attrs=n["attrs"], code=text(n)) for n in doc.find("script")
            if n["attrs"].get("type") not in {"application/ld+json", "module"}]


def metrika(doc):
    return [dict(tag=n["tag"], attrs=n["attrs"], code=text(n)) for n in doc.nodes
            if (n["tag"] == "script" and re.search(r"ym\(|mc\.yandex", text(n)))
            or (n["tag"] == "img" and "mc.yandex." in n["attrs"].get("src", ""))]


def counter_script(n):
    return n["tag"] == "script" and bool(re.search(r"\bym\s*\(|mc\.yandex", text(n) + " " + n["attrs"].get("src", "")))


def raw_counters(doc):
    return [m[0] for m in re.finditer(r"<script\b[^>]*>[\s\S]*?</script\s*>", doc.raw, re.I)
            if re.search(r"\bym\s*\(|mc\.yandex", m[0])]


def raw_counter_noscripts(doc):
    return [m[0] for m in re.finditer(r"<noscript\b[^>]*>[\s\S]*?</noscript\s*>", doc.raw, re.I)
            if "mc.yandex" in m[0]]


def local(route, ref):
    u = urlsplit(urljoin(ORIGIN + route, ref))
    return (unquote(u.path or "/"), unquote(u.fragment)) if u.scheme in {"http", "https"} and u.netloc == "shanmon74.ru" else None


def route_file(root, route):
    return root / route.lstrip("/") / "index.html"


def sitemap(root, built=False):
    path = root / ("sitemap.xml" if built else "public/sitemap.xml")
    return [n.text for n in ET.parse(path).getroot().iter() if n.tag.split("}")[-1] == "loc"]


def inputs(root):
    config = (root / "vite.config.js").read_text()
    block = re.search(r"\binput\s*:\s*\{([^}]+)\}", config)
    if not block:
        raise ValueError("Unsupported Vite input syntax: explicit input object expected")
    files = re.findall(r":\s*['\"]([^'\"]+\.html)['\"]", block[1])
    return ["/" if f == "index.html" else "/" + str(Path(f).parent).strip("/") + "/" for f in files]


def image_size(p):
    b = p.read_bytes()
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        if b[12:16] == b"VP8X":
            return (int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1)
        if b[12:16] == b"VP8 ":
            return tuple(v & 0x3fff for v in struct.unpack("<HH", b[26:30]))
        if b[12:16] == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return ((v & 0x3fff) + 1, ((v >> 14) & 0x3fff) + 1)
    return None


def schema_nodes(v):
    if isinstance(v, dict):
        yield v
        for x in v.values():
            yield from schema_nodes(x)
    elif isinstance(v, list):
        for x in v:
            yield from schema_nodes(x)


def risky_prices(s):
    return set(re.findall(r"\b\d[\d\s.,]*\s*(?:₽|руб(?:лей|ля)?\.?)", s, re.I))


EXAMPLE_ROUTE = "/instrumenty/raschet-prostoya-ekskavatora-pogruzchika/"
EXAMPLE_HEADING = "Условный пример: 5 200 ₽"
EXAMPLE_DISCLAIMER = "Все суммы ниже условные, не цены услуг SHANMON или рынка."
EXAMPLE_AMOUNTS = {"300 ₽", "1 000 ₽", "1 200 ₽", "1 400 ₽", "2 000 ₽", "2 600 ₽", "5 000 ₽", "5 200 ₽"}


def guarded_visible_prices(doc, route):
    """Only exempt the eight explicitly fictional amounts in one labelled section.

    An identical amount elsewhere still trips the claim guard. Schema is separate
    and never exempt. Missing heading/disclaimer or duplicate section removes the
    exemption entirely; this is intentionally a very narrow editorial contract.
    """
    def without(node, excluded):
        if node is excluded or hidden(node):
            return ""
        return "".join(c if isinstance(c, str) else without(c, excluded) for c in node["children"])

    if route != EXAMPLE_ROUTE:
        return risky_prices(visible_text(doc.root)), []
    sections = [n for n in doc.find("section") if not hidden(n)
                and "editorial-next" in n["attrs"].get("class", "").split()
                and any(norm(visible_text(h)) == EXAMPLE_HEADING
                        for h in doc.find("h2") if ancestor(h, n))]
    if len(sections) != 1 or not any(norm(visible_text(p)).startswith(EXAMPLE_DISCLAIMER)
                                      for p in doc.find("p") if ancestor(p, sections[0])):
        return risky_prices(visible_text(doc.root)), []
    section = sections[0]
    included = risky_prices(visible_text(section))
    allowed = included & EXAMPLE_AMOUNTS
    return risky_prices(without(doc.root, section)) | (included - allowed), sorted(allowed)


def guarded_schema(nodes):
    return Counter(stable(n) for n in nodes if n.get("@type") in {"Review", "AggregateRating"}
                   or any(k in n for k in ("price", "lowPrice", "highPrice", "ratingValue", "reviewCount")))


def other_integrations(doc):
    return [dict(attrs=n["attrs"], code=text(n)) for n in doc.find("script")
            if n["attrs"].get("type") not in {"application/ld+json", "module"} and not counter_script(n)]


def public_contract(doc):
    """Only immutable public integration values needed by validate; no HTML copy."""
    schemas = [text(n) for n in doc.find("script") if n["attrs"].get("type") == "application/ld+json"]
    nodes = [node for value in schemas for node in schema_nodes(json.loads(value))]
    return dict(
        h1=[norm(text(n)) for n in doc.find("h1")], forms=contract(doc),
        titles=[norm(text(n)) for n in doc.find("title")],
        descriptions=[n["attrs"].get("content", "") for n in doc.find("meta") if n["attrs"].get("name") == "description"],
        counterScripts=raw_counters(doc), counterNoscripts=raw_counter_noscripts(doc),
        metrika=metrika(doc), integrations=integrations(doc), otherIntegrations=other_integrations(doc),
        modules=[n["attrs"] for n in doc.find("script") if n["attrs"].get("type") == "module"],
        numericPrices=sorted(risky_prices(visible_text(doc.root))), guardedSchema=dict(guarded_schema(nodes)),
        visibleCopySHA256=hashlib.sha256(norm(visible_text(doc.root)).encode()).hexdigest(),
        schemaSHA256=hashlib.sha256(stable(schemas).encode()).hexdigest())


def validate(docs, root, baseline, expected, built=False, strict=True, asset_root=None, tracking_coverage=False):
    checks, changes = [], {}

    def check(route, name, passed, evidence=None):
        checks.append(dict(route=route, name=name, passed=bool(passed), evidence=evidence))

    title_values, description_values = [], []
    graph = {r: set() for r in docs}
    for route, doc in docs.items():
        def c(name, passed, evidence=None):
            check(route, name, passed, evidence)
        titles = [norm(text(n)) for n in doc.find("title")]
        desc = [n["attrs"].get("content", "") for n in doc.find("meta") if n["attrs"].get("name", "").lower() == "description"]
        canon = [n["attrs"].get("href") for n in doc.find("link") if "canonical" in n["attrs"].get("rel", "").split()]
        robots = [n["attrs"].get("content", "").lower() for n in doc.find("meta") if n["attrs"].get("name", "").lower() == "robots"]
        c("html lang ru", len(doc.find("html")) == 1 and doc.find("html")[0]["attrs"].get("lang", "").lower() in {"ru", "ru-ru"})
        h1 = doc.find("h1")
        c("single statically visible nonempty H1", len(h1) == 1 and not hidden(h1[0]) and norm(visible_text(h1[0])) != "")
        c("single nonempty title and description", len(titles) == len(desc) == 1 and bool(titles[0]) and bool(desc[0]), dict(titles=titles, descriptions=desc))
        title_values.extend(titles)
        description_values.extend(desc)
        c("absolute HTTPS self canonical", canon == [ORIGIN + route], canon)
        tokens = set(re.split(r"[\s,]+", robots[0])) if len(robots) == 1 else set()
        c("single index follow robots", len(robots) == 1 and {"index", "follow"} <= tokens and not {"noindex", "nofollow", "none"} & tokens, robots)
        ids = [n["attrs"]["id"] for n in doc.nodes if n["attrs"].get("id")]
        c("unique element IDs", len(ids) == len(set(ids)))
        schemas, errors = [], []
        for n in doc.find("script"):
            if n["attrs"].get("type") == "application/ld+json":
                try:
                    schemas.extend(schema_nodes(json.loads(text(n))))
                except ValueError as e:
                    errors.append(str(e))
        c("JSON-LD parses", not errors, errors)
        if strict and route != "/":
            crumbs = [n for n in doc.find("nav") if "breadcrumb" in (n["attrs"].get("class", "") + " " + n["attrs"].get("aria-label", "")).lower() or "крош" in n["attrs"].get("aria-label", "").lower()]
            lists = [n for n in schemas if n.get("@type") == "BreadcrumbList"]
            ok, evidence = False, {}
            if len(crumbs) == len(lists) == 1:
                items = lists[0].get("itemListElement", [])
                lis = [n for n in doc.find("li") if ancestor(n, crumbs[0])]
                actual = []
                for li in lis:
                    links = [n for n in doc.find("a") if ancestor(n, li)]
                    actual.append(dict(name=norm(visible_text(li)), item=urljoin(ORIGIN + route, links[0]["attrs"].get("href", "")) if links else ORIGIN + route))
                declared = [dict(name=norm(i.get("name", "")), item=i.get("item", {}).get("@id") if isinstance(i.get("item"), dict) else i.get("item")) for i in items]
                ok = len(actual) >= 2 and actual == declared and [i.get("position") for i in items] == list(range(1, len(items) + 1)) and declared[-1]["item"] == ORIGIN + route and not hidden(crumbs[0])
                evidence = dict(visible=actual, schema=declared)
            c("visible breadcrumbs match BreadcrumbList names URLs positions", ok, evidence)
        if route in baseline:
            b = baseline[route]
            c("form business contract exact", contract(doc) == b["forms"])
            c("baseline H1 text unchanged", [norm(text(n)) for n in h1] == b["h1"])
            if tracking_coverage:
                original = baseline["/"]
                expected_script = original["counterScripts"]
                expected_noscript = original["counterNoscripts"]
                original_valid = (len(expected_script) == len(expected_noscript) == 1
                                  and len(re.findall(r'\bym\s*\(\s*107081419\s*,\s*["\']init["\']', expected_script[0])) == 1
                                  and "https://mc.yandex.ru/watch/107081419" in expected_noscript[0])
                # Source is byte-exact, including snippet whitespace. Vite may
                # normalize markup; built inline code and pixel attrs stay exact.
                exact = (raw_counters(doc) == expected_script and raw_counter_noscripts(doc) == expected_noscript) if not built else metrika(doc) == original["metrika"]
                c("one exact original Metrika initialization and noscript pixel", original_valid and exact and metrika(doc) == original["metrika"],
                  dict(policy="Allowlisted homepage counter copied once; no changed IDs, options, goals or extra counters.", sourceByteExact=not built))
                c("other non-module integrations exact", other_integrations(doc) == b["otherIntegrations"])
                pixel_parent = [n for n in doc.find("img") if "mc.yandex." in n["attrs"].get("src", "")]
                c("counter pixel inside exactly one original noscript", len(raw_counter_noscripts(doc)) == 1 and len(pixel_parent) == 1 and any(a["tag"] == "noscript" for a in ancestors(pixel_parent[0])))
            else:
                c("Metrika scripts IDs pixels exact", metrika(doc) == b["metrika"])
                c("non-module integrations exact", integrations(doc) == b["integrations"])
            if not built:
                module = lambda d: [n["attrs"] for n in d.find("script") if n["attrs"].get("type") == "module"]
                c("source module entry exact", module(doc) == b["modules"])
            current = public_contract(doc)
            changes[route] = dict(metadataChanged=titles != b["titles"] or desc != b["descriptions"],
                                   visibleCopyChanged=current["visibleCopySHA256"] != b["visibleCopySHA256"],
                                   metrikaCoverageAdded=tracking_coverage and route != "/" and metrika(doc) != b["metrika"],
                                   schemaChanged=current["schemaSHA256"] != b["schemaSHA256"],
                                  policy="Metadata and copy changes allowed; semantic/factual approval is separate.")
        if strict:
            products = [n for n in schemas if n.get("@type") == "Product" or isinstance(n.get("@type"), list) and "Product" in n["@type"]]
            c("Product does not directly declare seller", all("seller" not in p for p in products))
        # This is a conservative new-claim guard, not a fact verifier.
        prior = baseline.get(route)
        guarded_prices, excepted = guarded_visible_prices(doc, route)
        new_prices = guarded_prices - set(prior["numericPrices"] if prior else [])
        additions = list((guarded_schema(schemas) - Counter(prior["guardedSchema"] if prior else {})).elements())
        c("no new unapproved numeric prices review rating schema", not new_prices and not additions,
          dict(newNumericPrices=sorted(new_prices), newSchemaClaims=additions,
               exceptedConditionalExamplePrices=excepted,
               policy="Exact calculator-route conditional example section + disclaimer + eight fixed amounts only; no exception outside section or for schema."))
        for n in doc.find("a"):
            ref = n["attrs"].get("href")
            target = local(route, ref) if ref is not None else None
            if not target:
                continue
            dest, fragment = target
            if dest in docs:
                graph[route].add(dest)
                target_ids = {x["attrs"].get("id") for x in docs[dest].nodes}
                c("local href anchor exists", not fragment or fragment in target_ids, dict(href=ref, target=dest))
            else:
                c("local href file exists", asset_path(root, dest, built, asset_root).is_file() and not dest.endswith(("/", ".html")), dict(href=ref, target=dest))
        for n in doc.nodes:
            refs = []
            if n["tag"] in {"img", "script", "source"} and n["attrs"].get("src"):
                refs.append(n["attrs"]["src"])
            if n["tag"] in {"img", "source"} and n["attrs"].get("srcset"):
                refs.extend(part.strip().split()[0] for part in n["attrs"]["srcset"].split(",") if part.strip())
            if n["tag"] == "link" and set(n["attrs"].get("rel", "").split()) & {"stylesheet", "icon", "modulepreload"}:
                refs.append(n["attrs"].get("href", ""))
            for ref in refs:
                target = local(route, ref)
                if target:
                    p = asset_path(root, target[0], built, asset_root)
                    c("local asset exists", p.is_file(), ref)
                    if n["tag"] == "img" and p.is_file() and ref == n["attrs"].get("src"):
                        size = image_size(p)
                        if size:
                            attrs = n["attrs"]
                            declared = (attrs.get("width", ""), attrs.get("height", ""))
                            c("raster intrinsic dimensions exact", declared == tuple(map(str, size)), dict(src=ref, intrinsic=size, declared=declared))
                            hero = attrs.get("fetchpriority") == "high" or any("hero" in a["attrs"].get("class", "") for a in ancestors(n))
                            c("hero not lazy; other raster images lazy", attrs.get("loading") != "lazy" if hero else attrs.get("loading") == "lazy", dict(src=ref, hero=hero, loading=attrs.get("loading")))
    check("*", "unique titles", len(title_values) == len(set(title_values)), title_values)
    check("*", "unique descriptions", len(description_values) == len(set(description_values)), description_values)
    depths, queue = {"/": 0}, deque(["/"])
    while queue:
        r = queue.popleft()
        for nxt in graph.get(r, set()):
            if nxt not in depths:
                depths[nxt] = depths[r] + 1
                queue.append(nxt)
    check("*", "all expected pages reachable from homepage within three clicks", set(depths) == set(expected) and max(depths.values(), default=99) <= 3, depths)
    return checks, changes


def ancestors(n):
    while n.get("parent"):
        n = n["parent"]
        yield n


def ancestor(n, parent):
    return any(a is parent for a in ancestors(n))


def asset_path(root, route, built, asset_root=None):
    rel = route.lstrip("/")
    if ".." in Path(rel).parts:
        raise ValueError("Path traversal")
    if asset_root:
        return asset_root / "public" / rel if (asset_root / "public" / rel).is_file() else asset_root / rel
    return root / rel if built or (root / rel).is_file() else root / "public" / rel


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", help="Historical full site snapshot directory (optional; default uses versioned minimal public contract)")
    ap.add_argument("--contract", default="scripts/fixtures/seo-before.json", help="Minimal public integration contract")
    ap.add_argument("--candidate", default=".")
    ap.add_argument("--dist", help="Also validate actual built HTML and sitemap (no build is performed)")
    ap.add_argument("--manifest", help="Approved JSON fixture: {paths:[...], intents:{route: unique intent}}")
    ap.add_argument("--out", required=True, help="NEW directory under reports/seo")
    ap.add_argument("--baseline-only", action="store_true", help="Baseline fixture sanity; breadcrumbs not required; missing snapshot assets resolved from project")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    out = (ROOT / args.out).resolve()
    if out.parent != ROOT / "reports/seo":
        ap.error("--out must be a NEW immediate child of reports/seo")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.mkdir(exist_ok=False)
    if args.baseline_only and not args.baseline:
        ap.error("--baseline-only requires an explicit historical --baseline directory")
    base = (ROOT / args.baseline).resolve() if args.baseline else None
    candidate = base if args.baseline_only else (ROOT / args.candidate).resolve()
    if base:
        integrity = json.loads((base / "manifest.json").read_text())
        checks = [dict(route=f, name="baseline SHA256 integrity", passed=hashlib.sha256((base / f).read_bytes()).hexdigest() == sha) for f, sha in integrity.items()]
        baseline_paths = [urlsplit(u).path for u in sitemap(base)]
        baseline = {r: public_contract(HTML(route_file(base, r).read_text())) for r in baseline_paths}
        app_sha = hashlib.sha256((base / "app.js").read_bytes()).hexdigest()
        defaults = dict(paths=baseline_paths, intents=None)
    else:
        fixture_path = ROOT / args.contract
        fixture = json.loads(fixture_path.read_text())
        if fixture.get("version") != 1:
            raise ValueError("Unsupported public contract version")
        baseline_paths, baseline = fixture["paths"], fixture["routes"]
        app_sha = fixture["appSHA256"]
        defaults = dict(paths=baseline_paths, intents=fixture["intents"])
        checks = [dict(route="fixture", name="versioned public contract complete", passed=set(baseline) == set(baseline_paths) and all(
            set(b) == set(public_contract(HTML(""))) for b in baseline.values()))]
    expected_fixture = json.loads((ROOT / args.manifest).read_text()) if args.manifest else defaults
    expected = expected_fixture["paths"]
    drafts = expected_fixture.get("draftPaths", [])
    if len(expected) != len(set(expected)) or any(not re.fullmatch(r"/(?:[a-z0-9-]+/)*", r) for r in expected):
        raise ValueError("Fixture paths must be unique canonical directory routes")
    if len(drafts) != len(set(drafts)) or set(drafts) & set(expected) or any(
        not re.fullmatch(r"/(?:[a-z0-9-]+/)+", r) for r in drafts
    ):
        raise ValueError("Draft routes must be unique canonical paths outside published routes")
    if drafts:
        preview_fixture = json.loads((ROOT / "scripts/fixtures/seo-eight-routes.json").read_text())
        checks.append(dict(route="fixture", name="eight-route preview fixture includes published and draft routes",
                           passed=set(preview_fixture["paths"]) == set(expected) | set(drafts)
                           and set(preview_fixture.get("intents", {})) == set(preview_fixture["paths"])))
    intents = expected_fixture.get("intents")
    checks.append(dict(route="*", name="new routes require explicit unique intent fixture", passed=not (set(expected) - set(baseline_paths)) or bool(intents and set(intents) == set(expected) and all(intents.values()) and len(set(intents.values())) == len(expected))))
    before = {}
    changes = {}
    for mode, root, built in [("source", candidate, False)] + ([("build", (ROOT / args.dist).resolve(), True)] if args.dist else []):
        urls = sitemap(root, built)
        tracked = [root / "sitemap.xml"] if built else [root / "app.js", root / "vite.config.js", root / "public/sitemap.xml"]
        for f in tracked:
            before[str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
        checks.append(dict(route=mode, name="sitemap exact expected canonical URL set without duplicates", passed=len(urls) == len(expected) and set(urls) == {ORIGIN + r for r in expected}, evidence=urls))
        for draft in drafts:
            draft_file = route_file(root, draft)
            checks.append(dict(route=mode + draft, name="draft source retained / excluded from dist",
                               passed=not draft_file.exists() if built else draft_file.is_file(),
                               evidence=str(draft_file.relative_to(root))))
        if built:
            actual_html = sorted(str(f.relative_to(root)) for f in root.rglob("*.html"))
            # Public search-engine ownership tokens are assets, not indexable
            # landing routes. Exclude only the exact filename/content contract
            # and require the copied public file bytes to agree.
            verification_assets = []
            for name in actual_html:
                token = re.fullmatch(r"yandex_([0-9a-f]+)\.html", name)
                public_file = candidate / "public" / name
                if token and public_file.is_file() and (root / name).read_bytes() == public_file.read_bytes() and (root / name).read_text().strip() == "yandex-verification: " + token[1]:
                    verification_assets.append(name)
            actual_html = [name for name in actual_html if name not in verification_assets]
            expected_html = sorted((r.lstrip("/") + "index.html") for r in expected)
            checks.append(dict(route=mode, name="actual dist HTML exact expected file set", passed=actual_html == expected_html, evidence=dict(routes=actual_html, exactPublicVerificationAssets=verification_assets)))
        if not built:
            vite_routes = inputs(root)
            checks.append(dict(route=mode, name="Vite inputs exact expected route set", passed=len(vite_routes) == len(expected) and set(vite_routes) == set(expected), evidence=vite_routes))
        # Union prevents a dropped/extra sitemap or Vite route escaping inspection.
        discovered = set(expected) | {urlsplit(u).path for u in urls}
        if not built:
            discovered |= set(vite_routes)
        docs = {}
        for r in sorted(discovered):
            if not re.fullmatch(r"/(?:[a-z0-9-]+/)*", r):
                raise ValueError("Noncanonical discovered route: " + r)
            f = route_file(root, r)
            checks.append(dict(route=mode + r, name="actual route HTML exists", passed=f.is_file()))
            if f.is_file():
                raw = f.read_bytes()
                before[str(f)] = hashlib.sha256(raw).hexdigest()
                docs[r] = HTML(raw.decode())
        result, changed = validate(docs, root, baseline, expected, built, not args.baseline_only, ROOT if args.baseline_only else None, tracking_coverage=not args.baseline_only)
        if drafts:
            draft_links = []
            for route, doc in docs.items():
                for node in doc.find("a"):
                    href = node["attrs"].get("href", "")
                    target = local(route, href)
                    if target and target[0] in drafts:
                        draft_links.append(dict(route=route, href=href))
            checks.append(dict(route=mode, name="no published page links to draft routes",
                               passed=not draft_links, evidence=draft_links))
        for c in result:
            c["mode"] = mode
        checks.extend(result)
        changes[mode] = changed
        if not built:
            for draft in drafts:
                draft_file = route_file(root, draft)
                if draft_file.is_file():
                    # Preserve a separate source-only editorial contract. Never
                    # require a draft to be in the built sitemap or dist.
                    draft_doc = HTML(draft_file.read_text())
                    draft_result, _ = validate({**docs, draft: draft_doc}, root, baseline,
                                               [*expected, draft], tracking_coverage=True)
                    for item in draft_result:
                        if item["route"] == draft:
                            item["mode"] = "draft-source"
                            checks.append(item)
            app = root / "app.js"
            checks.append(dict(route="app.js", name="original app body retained; only authorized gallery import allowed",
                               **app_integration_contract(app.read_bytes(), app_sha, (root / "gallery.js").is_file())))
    if args.self_test:
        source = candidate
        raw = route_file(source, "/").read_text()
        cases = [
            ("broken anchor", re.sub(r'href="#[^"]+"', 'href="#seo-missing-anchor"', raw, count=1), "local href anchor exists"),
            ("canonical", raw.replace('href="https://shanmon74.ru/"', 'href="http://invalid.example/"', 1), "absolute HTTPS self canonical"),
            ("duplicate title", raw.replace("</head>", "<title>Duplicate fixture</title></head>"), "single nonempty title and description"),
            ("duplicate description", raw.replace("</head>", '<meta name="description" content="Duplicate fixture"></head>'), "single nonempty title and description"),
            ("form field", raw.replace('name="phone"', 'name="broken-phone"'), "form business contract exact"),
            ("hidden H1", re.sub(r"<h1\b", "<h1 hidden", raw, count=1), "single statically visible nonempty H1"),
        ]
        docs = {r: HTML(route_file(source, r).read_text()) for r in expected}
        for name, mutated, target in cases:
            assert mutated != raw, "Mutation did not apply: " + name
            fixture = dict(docs)
            fixture["/"] = HTML(mutated)
            result, _ = validate(fixture, source, baseline, expected, strict=False, asset_root=ROOT if args.baseline_only else None)
            detected = any(c["route"] == "/" and c["name"] == target and not c["passed"] for c in result)
            checks.append(dict(route="fixture", name="negative self-test detects " + name, passed=detected))
        route = next(r for r in expected if r != "/")
        name = "Fixture inner"
        crumbs = '<nav aria-label="Breadcrumb"><ol><li><a href="/">Главная</a></li><li aria-current="page">' + name + '</li></ol></nav>'
        schema = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Главная", "item": ORIGIN + "/"},
            {"@type": "ListItem", "position": 2, "name": name, "item": ORIGIN + route}]}
        # A synthetic breadcrumb-only fragment isolates agreement without relying
        # on a duplicate of the historical full page (or current breadcrumb copy).
        positive = crumbs + '<script type="application/ld+json">' + json.dumps(schema) + "</script>"
        for label, value, should_pass in [("matching breadcrumb fixture", positive, True), ("mismatched breadcrumb fixture", positive.replace('"name": "Fixture inner"', '"name": "Wrong fixture"'), False)]:
            fixture = dict(docs)
            fixture[route] = HTML(value)
            result, _ = validate(fixture, source, baseline, expected, strict=True, asset_root=ROOT if args.baseline_only else None)
            matches = [c for c in result if c["route"] == route and c["name"] == "visible breadcrumbs match BreadcrumbList names URLs positions"]
            checks.append(dict(route="fixture", name=label, passed=len(matches) == 1 and matches[0]["passed"] == should_pass))
        original_script = baseline["/"]["counterScripts"][0]
        original_pixel = baseline["/"]["counterNoscripts"][0]
        fixture_docs = {}
        for r, b in docs.items():
            fixture_raw = re.sub(r"<script\b[^>]*>[\s\S]*?</script\s*>",
                                lambda m: "" if re.search(r"\bym\s*\(|mc\.yandex", m[0]) else m[0], b.raw, flags=re.I)
            fixture_raw = re.sub(r"<noscript\b[^>]*>[\s\S]*?</noscript\s*>",
                                lambda m: "" if "mc.yandex" in m[0] else m[0], fixture_raw, flags=re.I)
            fixture_raw = fixture_raw.replace("</head>", original_script + "</head>").replace("</body>", original_pixel + "</body>")
            fixture_docs[r] = HTML(fixture_raw)
        result, _ = validate(fixture_docs, source, baseline, expected, strict=False, asset_root=ROOT if args.baseline_only else None, tracking_coverage=True)
        checks.append(dict(route="fixture", name="exact original tracking copy accepted on all five routes", passed=sum(c["passed"] for c in result if c["name"] == "one exact original Metrika initialization and noscript pixel") == 5))
        home = fixture_docs["/"].raw
        mutations = [
            ("second counter", home.replace("</head>", original_script + "</head>")),
            ("changed counter ID", home.replace("107081419", "100000001")),
            ("extra goal", home.replace("</head>", '<script>ym(107081419, "reachGoal", "fake-fixture");</script></head>')),
            ("duplicate pixel", home.replace("</body>", original_pixel + "</body>")),
            ("changed counter options", home.replace("webvisor: true", "webvisor: false")),
        ]
        for label, mutated in mutations:
            assert mutated != home, "Mutation did not apply: " + label
            fixture = dict(fixture_docs)
            fixture["/"] = HTML(mutated)
            result, _ = validate(fixture, source, baseline, expected, strict=False, asset_root=ROOT if args.baseline_only else None, tracking_coverage=True)
            detected = any(c["route"] == "/" and c["name"] == "one exact original Metrika initialization and noscript pixel" and not c["passed"] for c in result)
            checks.append(dict(route="fixture", name="negative tracking self-test detects " + label, passed=detected))
        if EXAMPLE_ROUTE in docs:
            target = "no new unapproved numeric prices review rating schema"
            example = docs[EXAMPLE_ROUTE].raw
            def guard(value, route=EXAMPLE_ROUTE):
                mutated_docs = dict(docs)
                mutated_docs[route] = HTML(value)
                result, _ = validate(mutated_docs, source, baseline, expected, strict=False,
                                     asset_root=ROOT if args.baseline_only else None)
                return next(c for c in result if c["route"] == route and c["name"] == target)
            positive = guard(example)
            checks.append(dict(route="fixture", name="conditional example exactly eight amounts accepted in labelled section",
                               passed=positive["passed"] and set(positive["evidence"]["exceptedConditionalExamplePrices"]) == EXAMPLE_AMOUNTS))
            example_mutations = [
                ("same allowed price outside section", example.replace("</main>", "<p>Продажа: 5 200 ₽</p></main>", 1)),
                ("unlisted price inside section", example.replace(EXAMPLE_DISCLAIMER, EXAMPLE_DISCLAIMER + " Пример 9 999 ₽.", 1)),
                ("missing conditional disclaimer", example.replace(EXAMPLE_DISCLAIMER, "Стоимость не уточнена.", 1)),
                ("mismatched conditional heading", example.replace(EXAMPLE_HEADING, "Стоимость: 5 200 ₽", 1)),
                ("schema numeric price", example.replace('"@type":"BreadcrumbList"', '"@type":"BreadcrumbList","price":"5200"', 1)),
            ]
            for label, mutated in example_mutations:
                assert mutated != example, "Mutation did not apply: " + label
                outcome = guard(mutated)
                checks.append(dict(route="fixture", name="negative conditional example detects " + label,
                                   passed=not outcome["passed"], evidence=outcome["evidence"]))
            other_route = next(r for r in docs if r not in {EXAMPLE_ROUTE, "/"})
            other = docs[other_route].raw
            assert "</main>" in other
            outside = guard(other.replace("</main>", "<p>Продажа: 5 200 ₽</p></main>", 1), other_route)
            checks.append(dict(route="fixture", name="negative conditional example detects identical price on another route",
                               passed=not outside["passed"], evidence=outside["evidence"]))
    checks.append(dict(route="*", name="parsed HTML stable during offline run", passed=all(hashlib.sha256(Path(f).read_bytes()).hexdigest() == h for f, h in before.items())))
    summary = dict(passed=sum(c["passed"] for c in checks), failed=sum(not c["passed"] for c in checks))
    report = dict(summary=summary, mode="baseline-only" if args.baseline_only else "candidate", checks=checks, changes=changes, hashes=before,
                  limitations=["Static visibility only, no computed CSS/browser QA.", "No fact verification; claim guards only detect new numeric prices and review/rating/price schema.",
                               "No production HTTP/indexing/ranking/28-day field RUM/CWV/INP inference.", "Breadcrumb agreement does not guarantee rich results.",
                               "No demand or semantic intent duplication inference; unique explicit intent IDs are a fixture contract.",
                               "Image pixel decoding supports PNG/WebP only; SVG/JPEG and CSS background/LCP selection require browser follow-up."])
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    (out / "expected-routes.json").write_text(json.dumps(expected_fixture, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(dict(output=str(out), **summary)))
    for c in checks:
        if not c["passed"]:
            print("FAIL", c.get("mode", ""), c["route"], c["name"], stable(c.get("evidence")))
    return int(summary["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
