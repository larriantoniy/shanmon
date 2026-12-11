"""One-off public-contract extraction. Inputs must be historical SITE/QA files,
never analytics exports. No complete HTML, user data or network records retained.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("seo_check", HERE / "seo-growth-check.py")
seo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seo)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    target = HERE / "fixtures" / name
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--browser", required=True, type=Path)
    ap.add_argument("--visual", required=True, type=Path)
    ap.add_argument("--seo", required=True, type=Path)
    args = ap.parse_args()
    before = json.loads(args.browser.read_text())
    assert len(before["checks"]) == 91
    write("browser-before.json", dict(
        version=1, provenance=dict(source="baseline-20261209-final/results.json", sha256=sha(args.browser)),
        checks=[{"name": c["name"], "pass": c["pass"]} for c in before["checks"]]))
    paths = ["/", "/harakteristiki/", "/lizing/", "/shanmon-388/", "/zapchasti-shanmon/"]
    docs = {r: seo.HTML(seo.route_file(args.visual, r).read_text()) for r in paths}
    model = docs["/shanmon-388/"]
    section = next(n for n in model.nodes if n["attrs"].get("id") == "comparison")
    table = next(n for n in model.find("table") if seo.ancestor(n, section))
    rows = [[seo.norm(seo.text(c)) for c in model.nodes if c["tag"] in {"th", "td"} and seo.ancestor(c, tr)]
            for tr in model.find("tr") if seo.ancestor(tr, table)]
    write("visual-before.json", dict(version=1,
        provenance=dict(source="complete-visual-rebuild-baseline-20261211-104504",
                        sha256={r: sha(seo.route_file(args.visual, r)) for r in paths}),
        faq={r: any("faq" in n["attrs"].get("class", "").split() for n in d.nodes) for r, d in docs.items()},
        comparisonRows=rows))
    manifest = json.loads((args.seo / "manifest.json").read_text())
    for name, digest in manifest.items():
        assert sha(args.seo / name) == digest, name
    baseline_paths = [seo.urlsplit(u).path for u in seo.sitemap(args.seo)]
    route_contracts = {r: seo.public_contract(seo.HTML(seo.route_file(args.seo, r).read_text())) for r in baseline_paths}
    write("seo-before.json", dict(version=1,
        provenance=dict(source="growth-baseline-20261211-112326", sha256=manifest),
        paths=baseline_paths,
        intents={"/": "model-purchase", "/harakteristiki/": "technical-specifications",
                 "/lizing/": "leasing-request", "/shanmon-388/": "model-comparison",
                 "/zapchasti-shanmon/": "parts-selection"},
        appSHA256=sha(args.seo / "app.js"), routes=route_contracts))


if __name__ == "__main__":
    main()
