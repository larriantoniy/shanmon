#!/usr/bin/env python3
"""Render a compact, non-causal Markdown baseline from a normalized Metrica bundle.

This is a report renderer, not a collector and not an analytics authority. It
renders partial bundles with explicit coverage limitations.
Every number is copied from the bundle; missing values are never turned into 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WINDOWS = ("7", "30", "90")
REPORT_ORDER = (
    "sources",
    "organic",
    "landing_pages",
    "popular_pages",
    "devices",
    "geography",
    "daily",
    "goals",
)


class BaselineError(Exception):
    """Invalid input or unsafe output request."""


def _fmt(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _cell(value: Any) -> str:
    return _fmt(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        out.append("| " + " | ".join(_cell(v) for v in row) + " |")
    return out


def _metric_keys(rows: list[dict[str, Any]]) -> list[str]:
    keys: list[str] = []
    for row in rows:
        for key in row:
            if key != "dimensions" and key not in keys:
                keys.append(key)
    return keys


def _window_rows(report: str, rows: list[dict[str, Any]], top: int) -> list[list[Any]]:
    metrics = _metric_keys(rows)
    if report == "daily":
        rows = sorted(rows, key=lambda r: tuple(r.get("dimensions") or ()))[-top:]
    elif report == "goals":
        rows = sorted(rows, key=lambda r: tuple(r.get("dimensions") or ()))[-top:]
    else:
        key = "pageviews" if report == "popular_pages" else "visits"
        rows = sorted(rows, key=lambda r: r.get(key) or 0, reverse=True)[:top]
    return [[", ".join(map(str, r.get("dimensions") or []))] + [r.get(k) for k in metrics] for r in rows]


def _report_sections(documents: dict[str, Any], top: int) -> list[str]:
    lines = ["", "### Report completeness", ""]
    lines += _table(
        ["Report", "Status", "Rows", "Complete", "Issues"],
        [
            [report, (documents.get(report) or {}).get("status"), len((documents.get(report) or {}).get("rows") or []),
             ((documents.get(report) or {}).get("completeness") or {}).get("complete"),
             "; ".join(((documents.get(report) or {}).get("completeness") or {}).get("issues") or []) or "none"]
            for report in REPORT_ORDER if report in documents
        ],
    )
    for report in REPORT_ORDER:
        doc = documents.get(report)
        if not doc:
            continue
        rows = doc.get("rows") or []
        if not rows:
            lines += ["", f"### {report}", "", "No rows returned. Empty is not a zero-traffic conclusion."]
            continue
        metrics = _metric_keys(rows)
        rendered = _window_rows(report, rows, top)
        note = f"showing {len(rendered)} of {len(rows)} rows"
        lines += ["", f"### {report} ({note})", ""]
        lines += _table(["dimensions"] + metrics, rendered)
    return lines


def validate(bundle: dict[str, Any], allow_synthetic: bool) -> None:
    if bundle.get("schema_version") == "3.0":
        if bundle.get("dataset") != "owner_provided" and not allow_synthetic:
            raise BaselineError("refusing synthetic combined bundle")
        if not isinstance(bundle.get("sites"), dict):
            raise BaselineError("combined bundle sites are missing")
        if not bundle["sites"] or any(not isinstance(domain, str) or not isinstance(site, dict)
                                      for domain, site in bundle["sites"].items()):
            raise BaselineError("combined bundle must keep explicit separate site sections")
        return
    if bundle.get("schema_version") != "2.0":
        raise BaselineError("unsupported schema_version; expected 2.0")
    if bundle.get("source") != "yandex_metrica":
        raise BaselineError("bundle source must be yandex_metrica")
    dataset = bundle.get("dataset")
    if dataset != "owner_provided" and not allow_synthetic:
        raise BaselineError("refusing non-owner dataset; pass --allow-synthetic only for tooling tests")
    if dataset == "owner_provided" and not str(bundle.get("counter_id", "")).isdigit():
        raise BaselineError("owner bundle must have a decimal counter_id")
    if str(bundle.get("counter_id", "")) == "":
        raise BaselineError("counter_id is missing")
    completeness = bundle.get("completeness")
    if not isinstance(completeness, dict):
        raise BaselineError("bundle completeness is missing")
    history = bundle.get("history")
    if not isinstance(history, dict):
        raise BaselineError("bundle history must be an object")
    windows = bundle.get("windows")
    if not isinstance(windows, dict) or any(w not in windows for w in WINDOWS):
        raise BaselineError("bundle must contain 7/30/90 windows")
    for name in WINDOWS:
        window = windows[name]
        if not isinstance(window, dict):
            raise BaselineError(f"window {name} must be an object")
        for side in ("current", "previous"):
            period = window.get(side)
            if not isinstance(period, dict) or not isinstance(period.get("reports"), dict):
                raise BaselineError(f"window {name} {side} period/reports are malformed")
            for report, document in period["reports"].items():
                if not isinstance(report, str) or not isinstance(document, dict):
                    raise BaselineError(f"window {name} {side} report is malformed")
                if not isinstance(document.get("rows", []), list):
                    raise BaselineError(f"window {name} {side} report rows must be an array")


def render(bundle: dict[str, Any], digest: str, top: int) -> str:
    if bundle.get("schema_version") == "3.0":
        lines = ["# Yandex combined baseline", "",
                 f"Dataset: {bundle.get('dataset')}; collected: {bundle.get('collected_at')}", ""]
        webmaster = bundle.get("webmaster") or {}
        lines += [f"Webmaster status: {webmaster.get('status', 'UNKNOWN')}"]
        if webmaster.get("error_code"):
            lines += [f"Webmaster error: {webmaster['error_code']}"]
        lines += [""]
        for domain in bundle["sites"]:
            site = bundle["sites"].get(domain, {})
            lines += [f"## {domain}", "",
                      f"Webmaster status: {site.get('webmaster', {}).get('status', 'UNKNOWN')}",
                      f"Metrica status: {site.get('metrica', {}).get('status', 'UNKNOWN')}"]
            met = site.get("metrica", {})
            if isinstance(met, dict) and met.get("windows"):
                lines += ["", "### Metrica bounded reports"]
                for window, data in met["windows"].items():
                    comparison = (data.get("comparison") or {}).get("status", "UNKNOWN")
                    lines += ["", f"#### {window} — comparison {comparison}"]
                    lines += _report_sections((data.get("current") or {}).get("reports", {}), top)
                    previous = (data.get("previous") or {}).get("reports", {})
                    if previous:
                        lines += ["", f"##### Metrica previous period ({window})"]
                        lines += _report_sections(previous, min(top, 5))
            wm = site.get("webmaster", {})
            for name, report in (wm.get("reports") or {}).items():
                lines += ["", f"### Webmaster {name}: {report.get('status', 'UNKNOWN')}"]
                for field in ("region_scope", "region_id", "documented_coverage",
                              "date_coverage_from_daily_statistics", "available_period"):
                    if field in report:
                        lines += [f"{field}: {_cell(json.dumps(report[field], ensure_ascii=False))}"]
                data = report.get("data")
                if isinstance(data, dict):
                    lines += [f"Period: {data.get('date_from', 'not echoed')} – {data.get('date_to', 'not echoed')}"]
                    lines += ["", "```json", json.dumps(data, ensure_ascii=False, indent=2), "```"]
                elif isinstance(data, list):
                    lines += ["", "| Normalized rows |", "|---|"]
                    lines += [f"| `{_cell(json.dumps(row, ensure_ascii=False))}` |" for row in data[:top]]
        return "\n".join(lines + ["", f"Bundle SHA-256: {digest}", ""])
    dataset = bundle.get("dataset")
    windows = bundle["windows"]
    lines: list[str] = [
        f"# Metrica baseline — counter {bundle.get('counter_id')}",
        "",
        "Generated from a normalized collector bundle. Observations only; no ranking, traffic, lead or causal claim.",
        "",
    ]
    if dataset != "owner_provided":
        lines += [
            "> **SYNTHETIC FIXTURE — NOT ANALYTICS.** This document exists only to test the renderer.",
            "",
        ]
    if (bundle.get("completeness", {}).get("complete") is not True
            or bundle.get("completeness", {}).get("status") != "OK"
            or bundle.get("history", {}).get("status") != "KNOWN"
            or any(
                windows[name][side].get("status") != "OK"
                for name in WINDOWS for side in ("current", "previous")
            )):
        lines += [
            "> **INSUFFICIENT DATA — PARTIAL BUNDLE.** Coverage and comparisons are "
            "unknown or incomplete; displayed rows are only returned observations.",
            "",
        ]
    history = bundle["history"]
    goal_ids = bundle.get("existing_goal_ids") or []
    goal_statuses = [
        (windows[name][side].get("reports", {}).get("goals") or {}).get("status")
        for name in WINDOWS for side in ("current", "previous")
    ]
    goal_label = (", ".join(map(str, goal_ids)) if goal_ids else
                  "UNKNOWN" if "UNKNOWN" in goal_statuses else
                  "none" if "NO_EXISTING_GOALS" in goal_statuses else "UNKNOWN")
    lines += [
        "## Provenance",
        "",
    ]
    lines += _table(
        ["Field", "Value"],
        [
            ["source", bundle.get("source")],
            ["dataset", dataset],
            ["counter_id", bundle.get("counter_id")],
            ["collected_at", bundle.get("collected_at")],
            ["bundle_sha256", digest],
            ["history.from", history.get("from")],
            ["history.to", history.get("to")],
            ["history.evidence", history.get("evidence")],
            ["existing_goal_ids", goal_label],
            ["completeness", bundle["completeness"].get("status")],
        ],
    )
    lines += ["", "Users are not additive across dimension rows. Goal reaches are not qualified leads.", ""]

    for name in WINDOWS:
        window = bundle["windows"][name]
        current = window["current"]
        comparison = window.get("comparison")
        comparison = comparison if isinstance(comparison, dict) else {}
        previous = window.get("previous")
        previous = previous if isinstance(previous, dict) else {}
        lines += [
            f"## Last {name} days",
            "",
        ]
        lines += _table(
            ["Period", "From", "To", "Status"],
            [
                ["current", (current.get("collection_period") or {}).get("from"), (current.get("collection_period") or {}).get("to"), current.get("status")],
                ["previous", (previous.get("collection_period") or {}).get("from"), (previous.get("collection_period") or {}).get("to"), previous.get("status")],
                ["comparison", None, None, comparison.get("status")],
            ],
        )
        if comparison.get("status") != "OK":
            lines += ["", f"**INSUFFICIENT_DATA** — comparison status `{_fmt(comparison.get('status'))}`; no period-over-period statement."]
        elif comparison.get("matched_days") is not None:
            lines += ["", f"Matched days: {comparison.get('matched_days')}. Adjacent equal windows; seasonality and weekday mix are not normalized."]
        documents = current.get("reports") or {}
        lines += _report_sections(documents, top)
        previous_documents = previous.get("reports") or {}
        if previous_documents:
            lines += ["", "### Previous period", ""]
            lines += _report_sections(previous_documents, min(top, 5))
    lines += [
        "",
        "## Limits",
        "",
        "- This baseline is descriptive. It does not prove demand, ranking, conversion or an SEO effect.",
        "- Missing, sampled or incomplete data remains visible as such; it is not converted into zero.",
        "- Goal reaches are events, not qualified leads. Qualified-lead definitions require owner approval.",
        "- Publication and post-period measurement are separate human decisions.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path, help="Normalized collector JSON")
    parser.add_argument("--out", required=True, type=Path, help="Baseline Markdown path")
    parser.add_argument("--top", type=int, default=10, help="Rows per report (default 10)")
    parser.add_argument("--allow-synthetic", action="store_true", help="Renderer tests only; marks the output as synthetic")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing baseline file")
    args = parser.parse_args(argv)

    if args.top < 1 or args.top > 100:
        parser.error("--top must be between 1 and 100")
    try:
        raw = args.bundle.read_bytes()
        bundle = json.loads(raw)
        if not isinstance(bundle, dict):
            raise BaselineError("bundle must be a JSON object")
        validate(bundle, args.allow_synthetic)
        if args.out.exists() and not args.force:
            raise BaselineError(f"{args.out} already exists; pass --force only for an intentional replacement")
        digest = hashlib.sha256(raw).hexdigest()
        document = render(bundle, digest, args.top)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(document, encoding="utf-8")
    except (OSError, ValueError, BaselineError) as exc:
        print(f"baseline error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "out": str(args.out),
        "bundle_sha256": hashlib.sha256(raw).hexdigest(),
        "counter_id": bundle.get("counter_id"),
        "dataset": bundle.get("dataset"),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synthetic": bundle.get("dataset") != "owner_provided",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
