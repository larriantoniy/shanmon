#!/usr/bin/env python3
"""Fixture-first, read-only collector for Yandex Metrica and Webmaster."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable


METRICA_URL = "https://api-metrika.yandex.net/stat/v1/data"
WEBMASTER_URL = "https://api.webmaster.yandex.net/v4"
SCHEMA_VERSION = "1.1"
METRICA_PAGE_SIZE = 1000
METRICA_MAX_REQUESTS = 10
WEBMASTER_PAGE_SIZE = 500
WEBMASTER_MAX_REQUESTS = 6  # API documents the TOP-3000, max 500 rows/request.
WEBMASTER_MAX_ROWS = 3000
REPORTS = {
    "sources": ("ym:s:trafficSource", None),
    "organic": ("ym:s:searchEngineRoot", "ym:s:trafficSource=='organic'"),
    "landing_pages": ("ym:s:startURLPath", None),
    "popular_pages": ("ym:pv:URLPath", None),
    "devices": ("ym:s:deviceCategory", None),
    "geography": ("ym:s:regionCountry,ym:s:regionArea", None),
    "daily": ("ym:s:date", None),
    "goals": ("ym:s:date", None),
}
BUNDLE_SCHEMA_VERSION = "2.0"
LOW_VOLUME_VISITS = 10  # Conservative evidence warning, not statistical significance.
METRICA_MAX_METRICS = 20
METRICA_MAX_GOAL_BATCHES = 50  # Local bound, not a claim about counter/API quotas.
DATASETS = {"synthetic_fixture", "owner_provided"}
# Existing public project routes only; arbitrary path segments can contain PII.
SAFE_PATHS = {"/", "/index.html"}
for _route in ("harakteristiki", "lizing", "zapchasti-shanmon", "shanmon-388"):
    SAFE_PATHS.update((f"/{_route}", f"/{_route}/", f"/{_route}/index.html"))


class CollectorError(RuntimeError):
    pass


def _date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid ISO date: {value}") from exc


def _get_json(
    url: str,
    token: str,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"OAuth {token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        open_request = opener or urllib.request.urlopen
        with open_request(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        exc.close()
        raise CollectorError(f"Yandex API returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise CollectorError("Yandex API request failed (network/timeout)") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectorError("Yandex API returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise CollectorError("Yandex API response must be a JSON object")
    if data.get("errors") or data.get("error"):
        raise CollectorError("Yandex API returned an error object")
    return data


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def _nonnegative_int(value: Any) -> int | None:
    if type(value) is not int and not (isinstance(value, str) and value.isascii() and value.isdigit()):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number >= 0 else None


def _period(payload: dict[str, Any], family: str) -> dict[str, str] | None:
    if family == "metrica":
        query = payload.get("query", {})
        if not isinstance(query, dict):
            return None
        start, end = query.get("date1"), query.get("date2")
    else:
        start, end = payload.get("date_from"), payload.get("date_to")
    if not isinstance(start, str) or not isinstance(end, str):
        return None
    try:
        first, last = dt.date.fromisoformat(start[:10]), dt.date.fromisoformat(end[:10])
    except ValueError:
        return None
    return {"from": first.isoformat(), "to": last.isoformat()} if first <= last else None


def _collect_pages(
    fetch_page: Callable[[int, int], dict[str, Any]],
    *,
    family: str,
    rows_field: str,
    count_field: str,
    offset_base: int,
    page_size: int,
    max_requests: int,
    max_rows: int | None,
    row_key: Callable[[dict[str, Any]], str],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any] | None]:
    """Fetch a bounded sequence of offset pages, preserving partial data."""
    rows: list[dict[str, Any]] = []
    seen: dict[str, dict[str, Any]] = {}
    offset = offset_base
    first_total: int | None = None
    period: dict[str, str] | None = None
    pages = successful_pages = raw_rows = duplicates = 0
    sampled = False
    issues: list[str] = []
    pagination_complete = False
    total_rounded = False

    while pages < max_requests:
        pages += 1
        try:
            payload = fetch_page(offset, page_size)
            if not isinstance(payload, dict) or payload.get("error") or payload.get("errors"):
                raise CollectorError("invalid API response object")
        except CollectorError as exc:
            if successful_pages == 0:
                raise
            issues.append(f"page request failed after partial data: {exc}")
            break
        successful_pages += 1

        page = payload.get(rows_field)
        if not isinstance(page, list):
            issues.append(f"page {pages} has no valid {rows_field} array")
            break
        if len(page) > page_size:
            issues.append(f"page {pages} exceeded the requested page size")
        reported_total = _nonnegative_int(payload.get(count_field))
        if reported_total is None:
            issues.append(f"page {pages} has no valid {count_field}")
        elif first_total is None:
            first_total = reported_total
        elif reported_total != first_total:
            issues.append("reported total changed during pagination")

        page_period = _period(payload, family)
        if page_period is None:
            issues.append(f"page {pages} does not report its available period")
        elif period is None:
            period = page_period
        elif page_period != period:
            issues.append("reported available period changed during pagination")

        sampled = sampled or payload.get("sampled") is True
        total_rounded = total_rounded or payload.get("total_rows_rounded") is True

        for item in page:
            if not isinstance(item, dict):
                issues.append(f"page {pages} contains a non-object row")
                continue
            raw_rows += 1
            key = row_key(item)
            if key in seen:
                duplicates += 1
                if seen[key] != item:
                    issues.append("duplicate row key has conflicting values")
                continue
            seen[key] = item
            rows.append(item)

        if reported_total is None or first_total is None:
            break
        target_total = first_total if max_rows is None else min(first_total, max_rows)
        if max_rows is not None and first_total > max_rows:
            issues.append(f"endpoint exposes at most {max_rows} rows; reported total is larger")
        next_offset = offset + len(page)
        rows_seen_by_offset = next_offset - offset_base
        if rows_seen_by_offset > target_total:
            issues.append("returned rows exceed the reported total")
            break
        if rows_seen_by_offset >= target_total:
            pagination_complete = True
            break
        if not page:
            issues.append("empty page before reported total was reached")
            break
        if next_offset <= offset:
            issues.append("pagination offset did not advance")
            break
        offset = next_offset
    else:
        if first_total is None or offset - offset_base < min(
            first_total, max_rows if max_rows is not None else first_total
        ):
            issues.append(f"request cap reached ({max_requests}) before all reported rows were fetched")

    if duplicates:
        issues.append(f"removed {duplicates} duplicate row(s) across pages")
    if sampled:
        issues.append("Metrica reports that the result is sampled")
    if total_rounded:
        issues.append("Metrica reports that total_rows is rounded")
    complete = pagination_complete and not issues
    return rows, {
        "complete": complete,
        "pagination_complete": pagination_complete,
        "pages_requested": pages,
        "request_cap": max_requests,
        "reported_total_rows": first_total,
        "rows_returned": raw_rows,
        "rows_unique": len(rows),
        "duplicates_removed": duplicates,
        "sampled": sampled,
        "issues": issues,
    }, period


def _normalize_metrica_row(row: dict[str, Any]) -> dict[str, Any]:
    source_dimensions = row.get("dimensions", [])
    if not isinstance(source_dimensions, list):
        source_dimensions = []
    dimensions = [
        item.get("name") if isinstance(item, dict) else item
        for item in source_dimensions
    ]
    values = row.get("metrics", [])
    if not isinstance(values, list):
        values = []
    return {
        "dimensions": dimensions,
        "visits": _number(values[0]) if len(values) > 0 else None,
        "users": _number(values[1]) if len(values) > 1 else None,
        "pageviews": _number(values[2]) if len(values) > 2 else None,
    }


def normalize_metrica(
    payload: dict[str, Any],
    date_from: str,
    date_to: str,
) -> dict[str, Any]:
    source_rows = payload.get("data", [])
    if not isinstance(source_rows, list):
        source_rows = []
    rows = [_normalize_metrica_row(item) for item in source_rows if isinstance(item, dict)]
    reported_total = _nonnegative_int(payload.get("total_rows"))
    sampled = payload.get("sampled") is True
    issues = []
    if len(rows) != len(source_rows):
        issues.append("response contains non-object rows")
    if _period(payload, "metrica") is None:
        issues.append("response does not report its available period")
    if reported_total is None:
        issues.append("response has no valid total_rows")
    elif reported_total != len(source_rows):
        issues.append("fixture/API response contains only a partial page")
    if sampled:
        issues.append("Metrica reports that the result is sampled")
    if payload.get("total_rows_rounded") is True:
        issues.append("Metrica reports that total_rows is rounded")
    pagination_complete = reported_total is not None and reported_total == len(source_rows)
    return {
        "source": "yandex_metrica",
        "period": {"from": date_from, "to": date_to},
        "available_period": _period(payload, "metrica"),
        "metrics": ["visits", "users", "pageviews"],
        "rows": rows,
        "metadata": {
            "counter_id": (payload.get("query") or {}).get("id") if isinstance(payload.get("query"), dict) else None,
            "sampled": sampled,
            "sample_share": payload.get("sample_share"),
            "data_lag_seconds": payload.get("data_lag"),
        },
        "completeness": {
            "complete": pagination_complete and not issues,
            "pagination_complete": pagination_complete,
            "pages_requested": 1,
            "request_cap": 1,
            "reported_total_rows": reported_total,
            "rows_returned": len(source_rows),
            "rows_unique": len(rows),
            "duplicates_removed": 0,
            "sampled": sampled,
            "issues": issues,
        },
    }


def _metrica_key(row: dict[str, Any]) -> str:
    dimensions = row.get("dimensions", [])
    return json.dumps(dimensions, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fetch_metrica(
    counter_id: str,
    date_from: str,
    date_to: str,
    token: str,
    *,
    report: str | None = None,
    goal_ids: tuple[int, ...] = (),
    get_json: Callable[..., dict[str, Any]] | None = None,
    dataset: str = "owner_provided",
) -> dict[str, Any]:
    if report == "goals" and len(goal_ids) > METRICA_MAX_METRICS:
        return _fetch_goal_batches(counter_id, date_from, date_to, token, goal_ids, get_json, dataset)
    metric_names = ["visits", "users", "pageviews"]
    common = {
        "ids": counter_id,
        "date1": date_from,
        "date2": date_to,
        "metrics": "ym:s:visits,ym:s:users,ym:s:pageviews",
        "dimensions": "ym:s:trafficSource",
    }
    if report is not None:
        if report not in REPORTS:
            raise CollectorError("unknown Metrica report")
        dimension, filters = REPORTS[report]
        common["dimensions"] = dimension
        if filters:
            common["filters"] = filters
        if report == "popular_pages":
            metric_names = ["pageviews"]
            common["metrics"] = "ym:pv:pageviews"
        elif report == "goals":
            if (not goal_ids or any(type(g) is not int or g <= 0 for g in goal_ids)
                    or len(set(goal_ids)) != len(goal_ids)):
                raise CollectorError("existing positive goal IDs are required")
            metric_names = [f"goal_{g}_reaches" for g in goal_ids]
            common["metrics"] = ",".join(f"ym:s:goal{g}reaches" for g in goal_ids)

    def request_page(offset: int, limit: int) -> dict[str, Any]:
        params = urllib.parse.urlencode({**common, "offset": offset, "limit": limit})
        return (get_json or _get_json)(f"{METRICA_URL}?{params}", token)

    raw_rows, completeness, period = _collect_pages(
        request_page,
        family="metrica",
        rows_field="data",
        count_field="total_rows",
        offset_base=1,
        page_size=METRICA_PAGE_SIZE,
        max_requests=METRICA_MAX_REQUESTS,
        max_rows=None,
        row_key=_metrica_key,
    )
    normalized_rows = [_normalize_metrica_row(row) for row in raw_rows]
    if report is not None:
        normalized_rows = []
        normalized_dates: set[str] = set()
        for row in raw_rows:
            dimensions = row.get("dimensions")
            values = row.get("metrics")
            if (not isinstance(dimensions, list)
                    or len(dimensions) != len(common["dimensions"].split(","))
                    or not isinstance(values, list) or len(values) != len(metric_names)
                    or any(_number(value) is None or value < 0 for value in values)):
                completeness["complete"] = False
                completeness["issues"].append("invalid report row shape or metrics")
                continue
            labels = [item.get("name") if isinstance(item, dict) else item for item in dimensions]
            if any(not isinstance(label, str) for label in labels):
                completeness["complete"] = False
                completeness["issues"].append("invalid dimension label")
                continue
            if report in ("daily", "goals"):
                try:
                    day = dt.date.fromisoformat(labels[0])
                    valid_day = dt.date.fromisoformat(date_from) <= day <= dt.date.fromisoformat(date_to)
                except ValueError:
                    valid_day = False
                if not valid_day:
                    completeness["complete"] = False
                    completeness["issues"].append("daily row outside the requested period or invalid date")
                    continue
                if labels[0] in normalized_dates:
                    completeness["complete"] = False
                    completeness["issues"].append("duplicate normalized daily date")
                    continue
                normalized_dates.add(labels[0])
            if report in ("landing_pages", "popular_pages"):
                # Never persist URL query strings, fragments, credentials or hostnames.
                # Only allowlisted route-like paths; redact arbitrary identifiers too.
                labels = [urllib.parse.urlsplit(label).path for label in labels]
                labels = [path if path in SAFE_PATHS
                          else "/[redacted-path]" for path in labels]
            normalized_rows.append({"dimensions": labels, **dict(zip(metric_names, values))})
    return {
        "source": "yandex_metrica",
        **({"dataset": dataset} if report is not None else {}),
        "period": {"from": date_from, "to": date_to},
        "available_period": period,
        "metrics": metric_names,
        "rows": normalized_rows,
        "metadata": {
            "counter_id": counter_id,
            "sampled": completeness["sampled"],
            "sample_share": None,
            "data_lag_seconds": None,
        },
        "completeness": completeness,
    }


def _fetch_goal_batches(
    counter_id: str, date_from: str, date_to: str, token: str,
    goal_ids: tuple[int, ...], get_json: Callable[..., dict[str, Any]] | None, dataset: str,
) -> dict[str, Any]:
    if (len(goal_ids) > METRICA_MAX_METRICS * METRICA_MAX_GOAL_BATCHES
            or len(set(goal_ids)) != len(goal_ids)
            or any(type(g) is not int or g <= 0 for g in goal_ids)):
        raise CollectorError("invalid goals or local goal-batch cap exceeded")
    batches = []
    rows_by_date: dict[str, dict[str, Any]] = {}
    issues = []
    date_sets = []
    expected_period = {"from": date_from, "to": date_to}
    for offset in range(0, len(goal_ids), METRICA_MAX_METRICS):
        ids = goal_ids[offset:offset + METRICA_MAX_METRICS]
        try:
            batch = fetch_metrica(counter_id, date_from, date_to, token, report="goals",
                                  goal_ids=ids, get_json=get_json, dataset=dataset)
        except CollectorError:
            batch = {"rows": [], "available_period": None,
                     "completeness": {"complete": False, "pages_requested": 1,
                                      "sampled": False, "issues": ["API_REQUEST_FAILED"]}}
        batches.append(batch["completeness"])
        dates = set()
        if not batch["completeness"]["complete"]:
            issues.append(f"goal batch {len(batches)} incomplete")
        if batch["available_period"] != expected_period:
            issues.append(f"goal batch {len(batches)} period mismatch")
        for row in batch["rows"]:
            day = row["dimensions"][0]
            dates.add(day)
            rows_by_date.setdefault(day, {"dimensions": [day]}).update(row)
        date_sets.append(dates)
    if any(dates != date_sets[0] for dates in date_sets[1:]):
        issues.append("goal batches have different date rows; missing values remain null, not zero")
    metrics = [f"goal_{g}_reaches" for g in goal_ids]
    rows = []
    for day, row in sorted(rows_by_date.items()):
        rows.append({"dimensions": [day], **{name: row.get(name) for name in metrics}})
    complete = not issues
    return {
        "source": "yandex_metrica", "dataset": dataset,
        "period": expected_period, "available_period": expected_period if complete else None,
        "metrics": metrics, "rows": rows,
        "metadata": {"counter_id": counter_id, "goal_batches": len(batches)},
        "completeness": {
            "complete": complete, "pagination_complete": complete,
            "pages_requested": sum(b["pages_requested"] for b in batches),
            "request_cap": METRICA_MAX_REQUESTS * len(batches),
            "reported_total_rows": len(rows) if complete else None,
            "rows_unique": len(rows), "sampled": any(b["sampled"] for b in batches),
            "issues": issues, "batches": batches,
        },
    }


def _normalize_webmaster_row(item: dict[str, Any]) -> dict[str, Any]:
    indicators = item.get("indicators", {})
    if not isinstance(indicators, dict):
        indicators = {}
    impressions = _number(indicators.get("TOTAL_SHOWS", item.get("shows", item.get("impressions"))))
    clicks = _number(indicators.get("TOTAL_CLICKS", item.get("clicks")))
    average_position = _number(
        indicators.get("AVG_SHOW_POSITION", item.get("position", item.get("avg_position")))
    )
    return {
        "query": item.get("query_text", item.get("query")),
        "impressions": impressions,
        "clicks": clicks,
        "average_position": average_position,
        "ctr": clicks / impressions if impressions not in (None, 0) and clicks is not None else None,
    }


def normalize_webmaster(
    payload: dict[str, Any],
    date_from: str,
    date_to: str,
) -> dict[str, Any]:
    source_rows = payload.get("queries", payload.get("data", []))
    if not isinstance(source_rows, list):
        source_rows = []
        malformed_rows = True
    else:
        malformed_rows = False
    rows = [
        _normalize_webmaster_row(item)
        for item in source_rows
        if isinstance(item, dict)
    ]
    if malformed_rows or len(rows) != len(source_rows):
        issues = ["response contains non-object query rows"]
    else:
        issues = []
    if not payload.get("date_from") or not payload.get("date_to"):
        issues.append("response does not report its available period")
    reported_total = _nonnegative_int(payload.get("count"))
    if reported_total is None:
        issues.append("response has no valid count")
    elif reported_total != len(rows):
        issues.append("fixture/API response contains only a partial page")
    pagination_complete = reported_total is not None and reported_total == len(rows)
    return {
        "source": "yandex_webmaster",
        "period": {"from": date_from, "to": date_to},
        "available_period": _period(payload, "webmaster"),
        "metrics": ["impressions", "clicks", "average_position", "ctr"],
        "rows": rows,
        "metadata": {
            "response_note": "CTR is derived as clicks / impressions; null when impressions are zero or unavailable."
        },
        "completeness": {
            "complete": pagination_complete and not issues,
            "pagination_complete": pagination_complete,
            "pages_requested": 1,
            "request_cap": 1,
            "reported_total_rows": reported_total,
            "rows_returned": len(rows),
            "rows_unique": len(rows),
            "duplicates_removed": 0,
            "sampled": None,
            "issues": issues,
        },
    }


def _webmaster_key(item: dict[str, Any]) -> str:
    key = item.get("query_id") or item.get("query_text") or item.get("query")
    return str(key) if key is not None else json.dumps(item, sort_keys=True, ensure_ascii=False)


def fetch_webmaster(
    host_id: str,
    user_id: str,
    date_from: str,
    date_to: str,
    token: str,
) -> dict[str, Any]:
    start, end = dt.date.fromisoformat(date_from), dt.date.fromisoformat(date_to)
    if end < start:
        raise CollectorError("Webmaster end date must be on or after start date")
    if (end - start).days > 6:
        raise CollectorError(
            "Webmaster popular queries document a past-week TOP-3000 view; "
            "longer historical coverage is not assumed"
        )
    base_url = (
        f"{WEBMASTER_URL}/user/{urllib.parse.quote(user_id)}/hosts/"
        f"{urllib.parse.quote(host_id)}/search-queries/popular"
    )

    def request_page(offset: int, limit: int) -> dict[str, Any]:
        params = urllib.parse.urlencode([
            ("order_by", "TOTAL_SHOWS"),
            ("query_indicator", "TOTAL_SHOWS"),
            ("query_indicator", "TOTAL_CLICKS"),
            ("query_indicator", "AVG_SHOW_POSITION"),
            ("date_from", date_from),
            ("date_to", date_to),
            ("offset", offset),
            ("limit", limit),
        ])
        return _get_json(f"{base_url}?{params}", token)

    raw_rows, completeness, period = _collect_pages(
        request_page,
        family="webmaster",
        rows_field="queries",
        count_field="count",
        offset_base=0,
        page_size=WEBMASTER_PAGE_SIZE,
        max_requests=WEBMASTER_MAX_REQUESTS,
        max_rows=WEBMASTER_MAX_ROWS,
        row_key=_webmaster_key,
    )
    normalized_rows = [_normalize_webmaster_row(row) for row in raw_rows]
    return {
        "source": "yandex_webmaster",
        "period": {"from": date_from, "to": date_to},
        "available_period": period,
        "metrics": ["impressions", "clicks", "average_position", "ctr"],
        "rows": normalized_rows,
        "metadata": {
            "response_note": "CTR is derived as clicks / impressions; null when impressions are zero or unavailable."
        },
        "completeness": completeness,
    }


def _identity(source: Any, dataset: Any, counter_id: Any) -> str:
    if source != "yandex_metrica" or not isinstance(dataset, str) or dataset not in DATASETS:
        raise CollectorError("unknown source/dataset provenance")
    if (not isinstance(counter_id, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", counter_id)
            or (dataset == "owner_provided" and not re.fullmatch(r"[1-9][0-9]*", counter_id))):
        raise CollectorError("invalid canonical counter identity")
    return f"{source}-{dataset}-{counter_id}"


def collect_metrica_suite(
    *,
    end: str,
    history_from: str | None,
    history_to: str | None,
    history_evidence: str | None,
    goals: list[dict[str, Any]] | None,
    fetch_report: Callable[[str, str, str, tuple[int, ...]], dict[str, Any]],
    fixture: bool = True,
    counter_id: str = "synthetic",
) -> dict[str, Any]:
    """Offline/injected collection; echoed query dates alone never prove history.

    goals must be the existing counter's goal objects, [] for confirmed no goals,
    None for unavailable discovery. No create/update operation exists.
    """
    end_date = dt.date.fromisoformat(end)
    dataset = "synthetic_fixture" if fixture else "owner_provided"
    _identity("yandex_metrica", dataset, counter_id)
    known_history = bool(history_from and history_to and history_evidence and history_evidence.strip())
    first = dt.date.fromisoformat(history_from) if known_history else None
    last = dt.date.fromisoformat(history_to) if known_history else None
    if known_history and first > last:
        raise CollectorError("valid evidenced history bounds are required")
    if not isinstance(goals, list):
        goals = None
    goal_ids = tuple(sorted({
        g["id"] for g in (goals or [])
        if isinstance(g, dict) and type(g.get("id")) is int and g["id"] > 0
    }))
    goals_valid = goals is not None and len(goal_ids) == len(goals)
    windows = {}
    all_complete = True
    for days in (7, 30, 90):
        periods = {}
        for side, finish in (("current", end_date), ("previous", end_date - dt.timedelta(days=days))):
            start = finish - dt.timedelta(days=days - 1)
            requested = {"from": start.isoformat(), "to": finish.isoformat()}
            lo, hi = (max(start, first), min(finish, last)) if known_history else (None, None)
            available = ({"from": lo.isoformat(), "to": hi.isoformat()}
                         if known_history and lo and hi and lo <= hi else
                         None if known_history else requested)
            full = available == requested
            issues = ([] if full and known_history else
                      ["INSUFFICIENT_DATA: history coverage is unknown"] if not known_history else
                      ["INSUFFICIENT_DATA: requested period exceeds evidenced history"])
            reports = {}
            for name in REPORTS:
                if name == "goals" and not goal_ids and goals_valid:
                    reports[name] = {"status": "NO_EXISTING_GOALS", "rows": [], "metrics": [],
                                     "completeness": {"complete": True, "issues": []}}
                    continue
                if name == "goals" and not goals_valid:
                    reports[name] = {"status": "UNKNOWN", "rows": [],
                                     "completeness": {"complete": False, "issues": ["existing goals unavailable/invalid"]}}
                    continue
                if available is None:
                    reports[name] = {"status": "INSUFFICIENT_DATA", "rows": [],
                                     "completeness": {"complete": False,
                                                      "issues": ["no overlap with evidenced history"]}}
                    continue
                try:
                    report = fetch_report(name, available["from"], available["to"], goal_ids)
                except CollectorError:
                    # Transport details/body/URLs may contain sensitive data; never persist them.
                    report = {"rows": [], "completeness": {"complete": False, "issues": ["API_REQUEST_FAILED"]}}
                if (report.get("source") is not None
                        and (report.get("source") != "yandex_metrica" or report.get("dataset") != dataset
                             or report.get("metadata", {}).get("counter_id") != counter_id)):
                    report = {"rows": [], "completeness": {"complete": False,
                              "issues": ["REPORT_IDENTITY_MISMATCH"]}}
                if report["completeness"]["complete"] and report.get("source") is None:
                    report = {"rows": [], "completeness": {"complete": False,
                              "issues": ["REPORT_PROVENANCE_MISSING"]}}
                good = report["completeness"]["complete"]
                if good and report.get("available_period") != available:
                    good = False
                    report["completeness"]["complete"] = False
                    report["completeness"]["issues"].append("API period differs from requested evidenced period")
                report["status"] = ("OK" if good and report["rows"] else
                                    "INSUFFICIENT_DATA" if good else "ERROR")
                if name == "sources" and good:
                    visit_values = [row.get("visits") for row in report["rows"]]
                    if any(value is None for value in visit_values):
                        issues.append("UNKNOWN: source visit total unavailable; low-volume check not computed")
                    elif sum(visit_values) < LOW_VOLUME_VISITS:
                        issues.append(f"INSUFFICIENT_DATA: visits below evidence floor {LOW_VOLUME_VISITS}")
                # organic/pages/goal reports may legitimately be empty; retain but do not
                # promote an empty report to a complete baseline.
                reports[name] = report
            usable = full and known_history and not issues and all(
                r["status"] in ("OK", "NO_EXISTING_GOALS") for r in reports.values())
            periods[side] = {
                "requested_period": requested, "collection_period": available,
                "status": "OK" if usable else "INSUFFICIENT_DATA",
                "issues": issues, "reports": reports,
            }
        comparable = all(p["status"] == "OK" for p in periods.values())
        windows[str(days)] = {
            **periods, "comparison": {
                "status": "OK" if comparable else "INSUFFICIENT_DATA",
                "matched_days": days if comparable else None,
                "note": "Adjacent equal calendar-day windows; no causal/statistical claim.",
            },
        }
        all_complete = all_complete and comparable
    return {
        "schema_version": BUNDLE_SCHEMA_VERSION, "source": "yandex_metrica",
        "dataset": dataset, "counter_id": counter_id,
        "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "history": {"from": history_from, "to": history_to, "evidence": history_evidence,
                    "status": "KNOWN" if known_history else "UNKNOWN",
                    "note": "Explicit input bounds, not inferred from echoed query dates or zero visits."},
        "existing_goal_ids": list(goal_ids), "windows": windows,
        "completeness": {"complete": all_complete, "status": "OK" if all_complete else "INSUFFICIENT_DATA"},
    }


def write_snapshot(bundle: dict[str, Any], output: Path) -> dict[str, str | bool]:
    """Append a dated attempt, atomically replace last-success only on full success.

    Caller must use the gitignored project-local output directory. Each file is
    atomically published; a failure between the two files leaves last-success intact.
    """
    expected = Path(__file__).resolve().parent / "output"
    if output.resolve() != expected or output.is_symlink():
        raise CollectorError("snapshots require tools/yandex/output")
    namespace = _identity(bundle.get("source"), bundle.get("dataset"), bundle.get("counter_id"))
    for window in bundle.get("windows", {}).values():
        for side in ("current", "previous"):
            for report in window[side]["reports"].values():
                if report.get("source") is not None or report.get("status") == "OK":
                    report_namespace = _identity(report.get("source"), report.get("dataset"),
                                                 report.get("metadata", {}).get("counter_id"))
                    if report_namespace != namespace:
                        raise CollectorError("mixed report provenance; snapshot rejected")
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = (json.dumps(bundle, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()

    def atomic(path: Path):
        fd, tmp = tempfile.mkstemp(prefix=".snapshot-", dir=output)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    target = output / f"{stamp}-{namespace}-{os.urandom(4).hex()}.json"
    atomic(target)
    promoted = bundle.get("completeness", {}).get("complete") is True
    # Keep synthetic baselines separate from any future owner-provided baseline.
    latest = output / f"last-success-{namespace}.json"
    if promoted:
        atomic(latest)
    return {"snapshot": target.name, "last_success": latest.name, "last_success_updated": promoted}


def fixture_suite(payload: dict[str, Any], end: str) -> dict[str, Any]:
    """Synthetic request router exercising the same report pagination as YAN-001."""
    if payload.get("dataset") != "synthetic_fixture":
        raise CollectorError("suite fixture must be explicitly synthetic")

    def fetch(name: str, start: str, finish: str, goal_ids: tuple[int, ...]):
        def fake_get(url: str, token: str):
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            for failure in payload.get("failures", []):
                if failure["report"] == name and failure.get("from", start) == start:
                    raise CollectorError("synthetic API failure")
            rows = payload["reports"][name]
            if name in ("daily", "goals"):
                # Fixture templates are explicitly synthetic, never historical evidence.
                rows = [{**row, "dimensions": [{"name": finish}]} for row in rows]
            if name == "goals":
                selected = query["metrics"][0].split(",")
                positions = [goal_ids.index(int(metric.removeprefix("ym:s:goal").removesuffix("reaches")))
                             for metric in selected]
                rows = [{**row, "metrics": [row["metrics"][i] for i in positions]} for row in rows]
            offset, limit = int(query["offset"][0]), int(query["limit"][0])
            return {"query": {"date1": start, "date2": finish},
                    "data": rows[offset - 1:offset - 1 + limit], "total_rows": len(rows),
                    "sampled": payload.get("sampled") is True}
        return fetch_metrica("synthetic", start, finish, "unused-fixture", report=name,
                             goal_ids=goal_ids, get_json=fake_get, dataset="synthetic_fixture")

    return collect_metrica_suite(
        end=end, history_from=payload.get("history", {}).get("from"),
        history_to=payload.get("history", {}).get("to"),
        history_evidence="synthetic fixture bounds" if payload.get("history") else None,
        goals=payload.get("goals"),
        fetch_report=fetch,
    )


def owner_suite(payload: dict[str, Any], end: str, counter_arg: str | None = None) -> dict[str, Any]:
    """Owner-only binding to the existing GET transport; never called live by tests."""
    counter_id = payload.get("counter_id")
    _identity(payload.get("source"), payload.get("dataset"), counter_id)
    if payload["dataset"] != "owner_provided":
        raise CollectorError("owner input must not be a synthetic fixture")
    if counter_arg is not None and counter_arg != counter_id:
        raise CollectorError("CLI/input counter identities differ")
    history = payload.get("history") or {}
    if not isinstance(history, dict):
        raise CollectorError("history input must be an object")
    for field in ("from", "to", "evidence"):
        if history.get(field) is not None and not isinstance(history[field], str):
            raise CollectorError("history bounds/evidence must be strings")
    goals_evidence = payload.get("goals_evidence")
    goals = payload.get("goals") if isinstance(goals_evidence, str) and goals_evidence.strip() else None
    token = os.environ.get("YANDEX_OAUTH_TOKEN")
    if not token:
        raise CollectorError("owner must supply YANDEX_OAUTH_TOKEN using the existing protected transport")

    def fetch(name: str, start: str, finish: str, ids: tuple[int, ...]):
        return fetch_metrica(counter_id, start, finish, token, report=name, goal_ids=ids)

    return collect_metrica_suite(
        end=end, history_from=history.get("from"), history_to=history.get("to"),
        history_evidence=history.get("evidence"), goals=goals, fetch_report=fetch,
        fixture=False, counter_id=counter_id,
    )


def direct_owner_suite(counter_id: str, end: str) -> dict[str, Any]:
    """Owner-only convenience mode; absent history/goals remain explicitly unknown."""
    _identity("yandex_metrica", "owner_provided", counter_id)
    token = os.environ.get("YANDEX_OAUTH_TOKEN")
    if not token:
        raise CollectorError("YANDEX_OAUTH_TOKEN is required; see reports/integration/yandex-api-plan.md")

    def fetch(name: str, start: str, finish: str, ids: tuple[int, ...]):
        return fetch_metrica(counter_id, start, finish, token, report=name, goal_ids=ids)

    return collect_metrica_suite(end=end, history_from=None, history_to=None,
                                 history_evidence=None, goals=None, fetch_report=fetch,
                                 fixture=False, counter_id=counter_id)


TARGET_HOSTS = ("shanmon74.ru",)
WEBMASTER_POST_SUFFIX = "/query-analytics/list"


def _webmaster_request(url: str, token: str, *, method: str = "GET",
                       body: dict[str, Any] | None = None,
                       opener: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Strict Webmaster transport: only documented reads and analytics POST."""
    parsed = urllib.parse.urlsplit(url)
    path = parsed.path
    parts = path.split("/")
    valid_paths = (
        path == "/v4/user"
        or (len(parts) == 4 and parts[:3] == ["", "v4", "user"])
        or (len(parts) == 5 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts")
        or (len(parts) == 6 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts")
        or (len(parts) == 7 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts"
            and parts[6] in ("summary", "diagnostics"))
        or (len(parts) == 8 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts"
            and parts[6] == "indexing" and parts[7] == "history")
        or (len(parts) == 8 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts"
            and parts[6] == "search-queries" and parts[7] == "popular")
        or (len(parts) == 8 and parts[:3] == ["", "v4", "user"] and parts[4] == "hosts"
            and parts[6] == "query-analytics" and parts[7] == "list")
    )
    if parsed.scheme != "https" or parsed.netloc != "api.webmaster.yandex.net" or not valid_paths:
        raise CollectorError("Webmaster request path is not allowlisted")
    if method not in ("GET", "POST") or (method == "POST" and not path.endswith(WEBMASTER_POST_SUFFIX)):
        raise CollectorError("Webmaster request method is not allowlisted")
    if method == "POST" and (not isinstance(body, dict) or set(body) - {
            "offset", "limit", "device_type_indicator", "search_location",
            "text_indicator", "region_ids", "filters", "sort_by_date"}):
        raise CollectorError("invalid analytics request body")
    data = json.dumps(body).encode() if method == "POST" else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"OAuth {token}", "Accept": "application/json",
        **({"Content-Type": "application/json"} if method == "POST" else {}),
    })
    try:
        with (opener or urllib.request.urlopen)(req, timeout=30) as response:
            result = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        err = CollectorError(f"HTTP_{code}")
        err.code = f"HTTP_{code}"
        raise err from None
    except (urllib.error.URLError, TimeoutError):
        err = CollectorError("NETWORK_ERROR")
        err.code = "NETWORK_ERROR"
        raise err from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise CollectorError("Webmaster INVALID_JSON") from None
    if not isinstance(result, dict):
        raise CollectorError("Webmaster INVALID_RESPONSE")
    if result.get("errors") or result.get("error"):
        raise CollectorError("Webmaster API_ERROR")
    return result


def _host_name(host: dict[str, Any]) -> str | None:
    value = (host.get("ascii_host_url") or host.get("unicode_host_url")
             or host.get("ascii_url") or host.get("url"))
    if not isinstance(value, str):
        return None
    try:
        parsed = urllib.parse.urlsplit(value if "://" in value else "https://" + value)
        return (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return None


def _safe_host_url(host: dict[str, Any] | None) -> str | None:
    """Persist only canonical URLs for configured target hosts."""
    if not isinstance(host, dict):
        return None
    name = _host_name(host)
    if name not in TARGET_HOSTS:
        return None
    value = (host.get("ascii_host_url") or host.get("unicode_host_url")
             or host.get("ascii_url") or host.get("url"))
    if not isinstance(value, str):
        return None
    try:
        parsed = urllib.parse.urlsplit(value if "://" in value else "https://" + value)
        if parsed.username is not None or parsed.password is not None:
            return None
        if (parsed.hostname or "").lower().rstrip(".") != name:
            return None
    except ValueError:
        return None
    return f"https://{name}/"


def _wm_call(user: str, host: str, suffix: str, token: str,
             query: str = "", body: dict[str, Any] | None = None) -> dict[str, Any]:
    return _webmaster_request(
        f"{WEBMASTER_URL}/user/{urllib.parse.quote(user)}/hosts/{urllib.parse.quote(host)}/{suffix}{query}",
        token, method="POST" if body is not None else "GET", body=body,
    )


def _safe_wm_value(value: Any) -> Any:
    """Keep documented aggregates/labels but remove URL query and fragment data."""
    if isinstance(value, dict):
        return {k: _safe_wm_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe_wm_value(v) for v in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        try:
            p = urllib.parse.urlsplit(value)
            return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))
        except ValueError:
            return "[redacted-url]"
    return value


WEBMASTER_PAGE_SIZE = 500
WEBMASTER_MAX_REQUESTS = 6


def _webmaster_pages(request: Callable[[int, int], dict[str, Any]],
                     field: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    offset = 0
    expected: int | None = None
    issues: list[str] = []
    pages = 0
    bounds: dict[str, str] = {}
    while pages < WEBMASTER_MAX_REQUESTS:
        pages += 1
        try:
            response = request(offset, WEBMASTER_PAGE_SIZE)
        except CollectorError as exc:
            issues.append(str(exc))
            break
        except (ValueError, TypeError, KeyError):
            issues.append("INVALID_RESPONSE")
            break
        for key in ("date_from", "date_to"):
            if isinstance(response.get(key), str):
                value = response[key]
                if key in bounds and bounds[key] != value:
                    issues.append("PERIOD_CHANGED")
                else:
                    bounds[key] = value
        page = response.get(field)
        if not isinstance(page, list):
            issues.append("INVALID_ROWS")
            break
        count = _nonnegative_int(response.get("count"))
        if count is None:
            issues.append("COUNT_UNAVAILABLE")
        elif expected is None:
            expected = count
        elif count != expected:
            issues.append("COUNT_CHANGED")
        raw_count = len(page)
        for item in page:
            if not isinstance(item, dict):
                issues.append("INVALID_ROW")
                continue
            query_id = item.get("query_id")
            text = item.get("text_indicator")
            complementary = item.get("popular_complementary_indicator")
            if query_id is not None:
                key = "id:" + str(query_id)
            elif isinstance(text, dict):
                key = "pair:" + json.dumps(
                    [text, complementary], ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
            else:
                key = "row:" + json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if key in seen:
                issues.append("DUPLICATE_ROW")
                continue
            seen.add(key)
            rows.append(item)
        if raw_count == 0:
            if expected is not None and offset < expected:
                issues.append("EARLY_END")
            break
        offset += raw_count
        if expected is not None and offset > expected:
            issues.append("ROWS_EXCEED_COUNT")
        if expected is not None and offset >= expected:
            break
    else:
        if expected is None or offset < expected:
            issues.append("REQUEST_CAP")
    return rows, {"pages_requested": pages, "request_cap": WEBMASTER_MAX_REQUESTS,
                  "reported_count": expected, "rows_returned": offset, "rows_unique": len(rows),
                  "complete": not issues and expected == len(rows), "issues": issues,
                  "available_period": ({"from": bounds["date_from"], "to": bounds["date_to"]}
                      if "date_from" in bounds and "date_to" in bounds else None)}


def _query_analytics_page(user: str, host: str, token: str, offset: int, limit: int,
                          text_indicator: str, region_ids: list[int] | None) -> dict[str, Any]:
    body: dict[str, Any] = {"offset": offset, "limit": limit, "text_indicator": text_indicator}
    if region_ids is not None:
        body["region_ids"] = region_ids
    return _wm_call(user, host, "query-analytics/list", token, body=body)


def _normalize_query_analytics(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
    normalized = []
    dates: list[str] = []
    for row in rows:
        label = (row.get("text_indicator") or {}).get("value")
        complementary = (row.get("popular_complementary_indicator") or {}).get("value")
        stats = row.get("statistics")
        if not isinstance(stats, list):
            continue
        by_date: dict[str, dict[str, Any]] = {}
        for stat in stats:
            if not isinstance(stat, dict):
                continue
            date, field, value = stat.get("date"), stat.get("field"), _number(stat.get("value"))
            if isinstance(date, str):
                dates.append(date)
                target = by_date.setdefault(date, {})
                key = {"IMPRESSIONS": "impressions", "CLICKS": "clicks",
                       "CTR": "ctr", "POSITION": "average_position", "DEMAND": "demand"}.get(field)
                if key:
                    target[key] = value
        daily = []
        for day in sorted(by_date):
            values = by_date[day]
            if values.get("ctr") is None and values.get("impressions") not in (None, 0) and values.get("clicks") is not None:
                values["ctr"] = 100 * values["clicks"] / values["impressions"]
                values["ctr_basis"] = "derived"
            daily.append({"date": day, **values})
        normalized.append({"text": label, "complementary_text": _safe_wm_value(complementary),
                           "daily_statistics": daily})
    coverage = {"from": min(dates), "to": max(dates)} if dates else None
    return normalized, coverage


def collect_webmaster(token: str, start: str, end: str, *,
                      target_hosts: tuple[str, ...] = TARGET_HOSTS) -> dict[str, Any]:
    root = _webmaster_request(f"{WEBMASTER_URL}/user", token)
    user = str(root.get("user_id", ""))
    if not user:
        raise CollectorError("Webmaster USER_ID_MISSING")
    listing = _webmaster_request(f"{WEBMASTER_URL}/user/{urllib.parse.quote(user)}/hosts", token)
    hosts = listing.get("hosts", [])
    sites: dict[str, Any] = {}
    for domain in target_hosts:
        match = next((h for h in hosts if isinstance(h, dict) and _host_name(h) == domain), None)
        if match is None:
            sites[domain] = {"status": "NOT_AVAILABLE", "reports": {}}
            continue
        hid = str(match.get("host_id", ""))
        site: dict[str, Any] = {"status": "AVAILABLE", "reports": {}}
        base = f"/user/{urllib.parse.quote(user)}/hosts/{urllib.parse.quote(hid)}"
        def attempt(name: str, fn: Callable[[], Any]) -> None:
            try:
                site["reports"][name] = {"status": "OK", "data": _safe_wm_value(fn())}
            except CollectorError as exc:
                status = "PARTIAL" if isinstance(exc, PartialWebmasterError) else "ERROR"
                code = getattr(exc, "code", "API_OR_RESPONSE_ERROR")
                site["reports"][name] = {"status": status, "error_code": code}
            except (ValueError, TypeError, KeyError):
                site["reports"][name] = {"status": "ERROR", "error_code": "INVALID_RESPONSE"}
        def host_data():
            response = _webmaster_request(WEBMASTER_URL + base, token)
            return {k: response.get(k) for k in ("verified", "host_data_status") if k in response}
        attempt("host", host_data)
        attempt("summary", lambda: _normalize_summary(_wm_call(user, hid, "summary", token)))
        attempt("diagnostics", lambda: _normalize_diagnostics(_wm_call(user, hid, "diagnostics", token)))
        histq = "?" + urllib.parse.urlencode({"date_from": start, "date_to": end})
        attempt("indexing_history", lambda: _normalize_history(_wm_call(user, hid, "indexing/history", token, histq)))
        popular_start = (dt.date.fromisoformat(end) - dt.timedelta(days=6)).isoformat()
        def popular_pages(offset: int, limit: int):
            params = urllib.parse.urlencode([("order_by", "TOTAL_SHOWS"),
                ("query_indicator", "TOTAL_SHOWS"), ("query_indicator", "TOTAL_CLICKS"),
                ("query_indicator", "AVG_SHOW_POSITION"), ("query_indicator", "AVG_CLICK_POSITION"),
                ("date_from", popular_start), ("date_to", end), ("offset", offset), ("limit", limit)])
            return _wm_call(user, hid, "search-queries/popular", token, "?" + params)
        popular, popular_meta = _webmaster_pages(popular_pages, "queries")
        popular_rows = []
        for item in popular:
            row = _normalize_webmaster_row(item)
            row.pop("ctr", None)  # Popular-query GET does not document a CTR indicator.
            row["query"] = item.get("query_text")
            popular_rows.append(row)
        site["reports"]["popular_queries"] = {"status": "OK" if popular_meta["complete"] else "PARTIAL",
            "pagination": popular_meta, "available_period": popular_meta["available_period"],
            "data": popular_rows}
        for region, scope in ((None, "ALL_REGIONS"), ([225], "RUSSIA")):
            for indicator in ("QUERY", "URL"):
                name = ("query" if indicator == "QUERY" else "url") + "_analytics_" + scope.lower()
                pages, meta = _webmaster_pages(lambda offset, limit, ti=indicator:
                    _query_analytics_page(user, hid, token, offset, limit, ti, region),
                    "text_indicator_to_statistics")
                normalized, coverage = _normalize_query_analytics(pages)
                site["reports"][name] = {"status": "OK" if meta["complete"] else "PARTIAL",
                    "region_scope": scope, "region_id": 225 if region else None,
                    "documented_coverage": "rolling_last_two_weeks",
                    "date_coverage_from_daily_statistics": coverage, "pagination": meta,
                    "data": normalized}
        site["available_period"] = {"query_analytics": "rolling last two weeks, daily dates from returned statistics",
                                    "popular_queries": "API-reported date bounds per response"}
        sites[domain] = site
    # Account/host identifiers are needed only for requests, not saved analytics.
    return {"status": "OK", "sites": sites}


class PartialWebmasterError(CollectorError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _normalize_summary(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "sqi": data.get("sqi"),
        "searchable_pages": data.get("searchable_pages_count", data.get("searchable_pages")),
        "excluded_pages": data.get("excluded_pages_count", data.get("excluded_pages")),
        "site_problems": data.get("site_problems_count", data.get("site_problems")),
    }


def _normalize_diagnostics(data: dict[str, Any]) -> list[dict[str, Any]]:
    entries = data.get("problems", data.get("diagnostics", []))
    if isinstance(entries, dict):
        entries = [dict(value, type=key) for key, value in entries.items() if isinstance(value, dict)]
    return [{k: row.get(k) for k in ("type", "severity", "state", "last_state_update") if k in row}
            for row in entries if isinstance(row, dict)] if isinstance(entries, list) else []


def _normalize_history(data: dict[str, Any]) -> list[dict[str, Any]]:
    indicators = data.get("indicators")
    if isinstance(indicators, dict):
        by_date: dict[str, dict[str, Any]] = {}
        for indicator, rows in indicators.items():
            if not isinstance(rows, list):
                continue
            key = indicator.lower()
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("date"), str):
                    by_date.setdefault(row["date"], {"date": row["date"]})[key] = _number(row.get("value"))
        return [by_date[date] for date in sorted(by_date)]
    # Tolerate legacy fixture rows; absent indicator values remain absent/unknown.
    entries = data.get("history", data.get("items", []))
    fields = ("date", "http_2xx", "http_3xx", "http_4xx", "http_5xx", "other")
    return [{k: row.get(k) for k in fields if k in row} for row in entries if isinstance(row, dict)] \
        if isinstance(entries, list) else []


def combined_owner(end: str, fixture: dict[str, Any] | None = None, *,
                   target_hosts: tuple[str, ...] = TARGET_HOSTS,
                   counters: dict[str, str] | None = None) -> dict[str, Any]:
    """Collect sources per explicit site; CLI defaults to SHANMON only.

    Optional sites/counters support synthetic isolation tests and reusable callers.
    An unkeyed fixture belongs to SHANMON only, never every requested site.
    """
    start = (dt.date.fromisoformat(end) - dt.timedelta(days=13)).isoformat()
    if fixture is not None:
        wm = fixture.get("webmaster", {})
        met = fixture.get("metrica", {})
    else:
        wm = None
        met = None
    try:
        wm_result = wm if wm is not None else (
            collect_webmaster(os.environ["YANDEX_WEBMASTER_OAUTH_TOKEN"], start, end,
                              target_hosts=target_hosts))
        wm_status = "OK"
    except (CollectorError, KeyError, ValueError):
        wm_result, wm_status = {"error_code": "COLLECTION_ERROR"}, "ERROR"
    metrica: dict[str, Any] = {}
    if counters is None:
        counters = ({} if fixture is not None else {
            "shanmon74.ru": os.environ.get("YANDEX_METRICA_COUNTER_ID", "107081419"),
        })
    for domain in target_hosts:
        counter = counters.get(domain)
        if met is not None:
            site_fixture = fixture.get("metrica_by_site", {}).get(domain) if fixture else None
            metrica[domain] = (site_fixture if site_fixture is not None else
                               met if domain == "shanmon74.ru" else {"status": "NOT_CONFIGURED"})
            continue
        if not counter:
            metrica[domain] = {"status": "NOT_CONFIGURED", "counter_id": None}
            continue
        if os.environ.get("YANDEX_OAUTH_TOKEN"):
            try:
                collected = direct_owner_suite(counter, end)
                collected["status"] = (
                    "COMPLETE" if collected.get("completeness", {}).get("complete") is True
                    else "PARTIAL"
                )
                metrica[domain] = collected
            except (CollectorError, ValueError, KeyError, TypeError):
                metrica[domain] = {"status": "ERROR", "error_code": "COLLECTION_ERROR",
                                   "counter_id": counter}
        else:
            metrica[domain] = {"status": "NOT_CONFIGURED", "counter_id": counter}
    # Do not duplicate account-wide discovery or off-target fixture sections.
    wm_public = {key: wm_result[key] for key in ("status", "error_code")
                 if isinstance(wm_result, dict) and key in wm_result}
    wm_sites = wm_result.get("sites", {}) if isinstance(wm_result, dict) else {}
    return {"schema_version": "3.0", "dataset": "owner_provided" if fixture is None else "synthetic_fixture",
            "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "period": {"from": start, "to": end},
            "webmaster": {"status": wm_status, **wm_public},
            "sites": {domain: {"webmaster": {
                key: value for key, value in wm_sites.get(domain, {}).items()
                if key in ("status", "reports", "available_period", "error_code")
            }, "metrica": metrica[domain]} for domain in target_hosts}}


def load_fixture(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CollectorError(f"cannot read fixture {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CollectorError("fixture must contain a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", required=True, choices=("metrica", "webmaster", "metrica-suite", "combined"))
    parser.add_argument("--from", dest="date_from", type=_date)
    parser.add_argument("--to", dest="date_to", required=True, type=_date)
    parser.add_argument("--fixture", type=Path, help="Read one saved API response; network is disabled")
    parser.add_argument("--owner-input", type=Path,
                        help="Owner only: explicit counter/history/existing-goal JSON; enables real GET suite")
    parser.add_argument("--snapshot", action="store_true", help="Suite only: save in gitignored tools/yandex/output")
    parser.add_argument("--counter-id")
    parser.add_argument("--host-id")
    parser.add_argument("--user-id")
    args = parser.parse_args(argv)
    if args.adapter == "combined":
        try:
            fixture = load_fixture(args.fixture) if args.fixture else None
            result = combined_owner(args.date_to.isoformat(), fixture)
            if args.snapshot:
                output = Path(__file__).resolve().parent / "output"
                output.mkdir(mode=0o700, parents=True, exist_ok=True)
                name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + "-combined.json"
                target = output / name
                fd, temporary = tempfile.mkstemp(prefix=".combined-", dir=output)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as stream:
                        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
                        stream.write("\n")
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, target)
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
                print(json.dumps({"snapshot": name}))
            else:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            metrica_collected = any(
                site.get("metrica", {}).get("status") in ("COMPLETE", "PARTIAL")
                for site in result["sites"].values()
            )
            return 0 if result["webmaster"]["status"] == "OK" or metrica_collected else 3
        except (CollectorError, OSError, ValueError, TypeError):
            print("collector: combined collection failed", file=sys.stderr)
            return 2
    if args.adapter == "metrica-suite":
        if args.fixture and args.owner_input:
            parser.error("choose --fixture or owner mode, not both")
        if not args.fixture and not args.owner_input and not args.counter_id:
            parser.error("owner mode requires --counter-id")
        try:
            result = (fixture_suite(load_fixture(args.fixture), args.date_to.isoformat()) if args.fixture else
                      owner_suite(load_fixture(args.owner_input), args.date_to.isoformat(), args.counter_id)
                      if args.owner_input else direct_owner_suite(args.counter_id, args.date_to.isoformat()))
            if args.snapshot:
                receipt = write_snapshot(result, Path(__file__).resolve().parent / "output")
                print(json.dumps({**receipt, "completeness": result["completeness"]}))
            else:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["completeness"]["complete"] else 3
        except (CollectorError, OSError, ValueError, KeyError, TypeError) as exc:
            print(f"collector: suite failed ({type(exc).__name__})", file=sys.stderr)
            return 2
    if args.snapshot:
        parser.error("--snapshot is supported only for metrica-suite")
    if args.owner_input:
        parser.error("--owner-input is supported only for metrica-suite")
    if args.date_from is None:
        parser.error("--from is required for legacy adapters")
    if args.date_to < args.date_from:
        parser.error("--to must be on or after --from")
    start, end = args.date_from.isoformat(), args.date_to.isoformat()

    try:
        if args.fixture:
            payload = load_fixture(args.fixture)
            result = normalize_metrica(payload, start, end) if args.adapter == "metrica" else normalize_webmaster(payload, start, end)
        else:
            args.counter_id = args.counter_id or os.getenv("YANDEX_METRICA_COUNTER_ID")
            args.host_id = args.host_id or os.getenv("YANDEX_WEBMASTER_HOST_ID")
            args.user_id = args.user_id or os.getenv("YANDEX_WEBMASTER_USER_ID")
            token = os.environ.get("YANDEX_OAUTH_TOKEN")
            if not token:
                raise CollectorError("YANDEX_OAUTH_TOKEN is required; see reports/integration/yandex-api-plan.md")
            if args.adapter == "metrica":
                if not args.counter_id:
                    raise CollectorError("YANDEX_METRICA_COUNTER_ID is required")
                result = fetch_metrica(args.counter_id, start, end, token)
            else:
                if not args.host_id or not args.user_id:
                    raise CollectorError("YANDEX_WEBMASTER_HOST_ID and YANDEX_WEBMASTER_USER_ID are required")
                result = fetch_webmaster(args.host_id, args.user_id, start, end, token)
    except CollectorError as exc:
        print(f"collector: {exc}", file=sys.stderr)
        return 2

    print(json.dumps({"schema_version": SCHEMA_VERSION, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
