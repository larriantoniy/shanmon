import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import baseline
import collector


def stat(date, field, value):
    return {"date": date, "field": field, "value": value}


class WebmasterCombinedTests(unittest.TestCase):
    def test_documented_host_fields_exact_match_and_discovery(self):
        self.assertEqual(collector._host_name({"ascii_host_url": "https://shanmon74.ru:443/"}),
                         "shanmon74.ru")
        self.assertEqual(collector._host_name({"unicode_host_url": "https://example.invalid/"}),
                         "example.invalid")
        self.assertNotEqual(collector._host_name({"ascii_host_url": "https://notshanmon74.ru/"}),
                            "shanmon74.ru")
        self.assertNotEqual(collector._host_name({"ascii_host_url": "https://www.shanmon74.ru/"}),
                            "shanmon74.ru")
        sanitized = collector._safe_host_url({
            "ascii_host_url": "https://shanmon74.ru/path?token=synthetic#fragment"
        })
        self.assertEqual(sanitized, "https://shanmon74.ru/")
        self.assertIsNone(collector._safe_host_url({
            "ascii_host_url": "https://user:pass@shanmon74.ru/private"
        }))
        self.assertIsNone(collector._safe_host_url({"ascii_host_url": "https://other.example/private"}))
        calls = []
        popular_ranges = []
        def fake(url, token, **kwargs):
            calls.append(url)
            if url.endswith("/user"):
                return {"user_id": 88}
            if url.endswith("/hosts"):
                return {"hosts": [
                    {"host_id": "h1", "ascii_host_url": "https://shanmon74.ru/"},
                    {"host_id": "wrong", "ascii_host_url": "https://notshanmon74.ru/"}]}
            if url.endswith("/summary"):
                return {"sqi": 9, "searchable_pages_count": 2,
                        "excluded_pages_count": 1, "site_problems_count": 3,
                        "ignored_blob": "discard"}
            if url.endswith("/diagnostics"):
                return {"problems": {"ROBOTS": {"severity": "ERROR", "state": "NEW"}}}
            if "indexing/history" in url:
                return {"indicators": {
                    "HTTP_2XX": [{"date": "2026-12-01", "value": 2}],
                    "HTTP_4XX": [{"date": "2026-12-01", "value": 1}]}}
            if "search-queries/popular" in url:
                parsed = collector.urllib.parse.urlsplit(url)
                popular_ranges.append(collector.urllib.parse.parse_qs(parsed.query))
                return {"count": 0, "queries": [], "date_from": "2026-12-01", "date_to": "2026-12-07"}
            if url.endswith("/hosts/h1"):
                return {"verified": True, "host_data_status": "OK", "extra": "drop"}
            return {"count": 0, "text_indicator_to_statistics": []}
        with patch.object(collector, "_webmaster_request", side_effect=fake):
            result = collector.collect_webmaster("synthetic", "2026-12-01", "2026-12-14")
        self.assertEqual(set(result["sites"]), {"shanmon74.ru"})
        self.assertEqual(result["sites"]["shanmon74.ru"]["status"], "AVAILABLE")
        for field in ("user_id", "host_id", "available_hosts"):
            self.assertNotIn(field, json.dumps(result))
        reports = result["sites"]["shanmon74.ru"]["reports"]
        self.assertEqual(reports["summary"]["data"], {"sqi": 9, "searchable_pages": 2,
                         "excluded_pages": 1, "site_problems": 3})
        self.assertEqual(reports["indexing_history"]["data"][0],
                         {"date": "2026-12-01", "http_2xx": 2, "http_4xx": 1})
        self.assertNotIn("extra", reports["host"]["data"])
        self.assertEqual(popular_ranges[0]["date_from"], ["2026-12-08"])
        self.assertEqual(popular_ranges[0]["date_to"], ["2026-12-14"])
        self.assertFalse(any("/hosts/wrong" in url for url in calls))
        with patch.object(collector, "_webmaster_request", side_effect=fake):
            explicit = collector.collect_webmaster("synthetic", "2026-12-01", "2026-12-14",
                target_hosts=("shanmon74.ru", "example.invalid"))
        self.assertEqual(explicit["sites"]["example.invalid"]["status"], "NOT_AVAILABLE")

    def test_transport_only_analytics_post_and_exact_body_schema(self):
        requests = []
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"count":0,"text_indicator_to_statistics":[]}'
        def opener(request, timeout):
            requests.append(request)
            return Response()
        with patch.object(collector.urllib.request, "urlopen", opener):
            collector._query_analytics_page("u", "h", "fake", 0, 500, "QUERY", [225])
            with self.assertRaises(collector.CollectorError):
                collector._webmaster_request(collector.WEBMASTER_URL + "/user/u/hosts/h/summary",
                    "fake", method="POST", body={})
        self.assertEqual(len(requests), 1)
        req = requests[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(json.loads(req.data), {
            "offset": 0, "limit": 500, "text_indicator": "QUERY", "region_ids": [225]})
        self.assertEqual(req.get_header("Content-type"), "application/json")

    def test_statistics_normalization_relation_metrics_and_actual_date_coverage(self):
        rows = [{"text_indicator": {"value": "мини трактор"},
                 "popular_complementary_indicator": {"value": "/catalog/388"},
                 "statistics": [stat("2026-12-02", "IMPRESSIONS", 100),
                                stat("2026-12-02", "CLICKS", 4),
                                stat("2026-12-02", "POSITION", 3.5),
                                stat("2026-12-02", "DEMAND", 200),
                                stat("2026-12-03", "CTR", 0.02)]}]
        result, coverage = collector._normalize_query_analytics(rows)
        self.assertEqual(coverage, {"from": "2026-12-02", "to": "2026-12-03"})
        self.assertEqual(result[0]["text"], "мини трактор")
        self.assertEqual(result[0]["complementary_text"], "/catalog/388")
        self.assertEqual(result[0]["daily_statistics"][0]["ctr"], 4.0)
        self.assertEqual(result[0]["daily_statistics"][0]["average_position"], 3.5)
        self.assertEqual(result[0]["daily_statistics"][0]["demand"], 200)
        self.assertEqual(result[0]["daily_statistics"][1]["ctr"], 0.02)

    def test_offset_pagination_and_partial_error_preserve_rows(self):
        calls = []
        def popular(offset, limit):
            calls.append((offset, limit))
            if offset == 500:
                raise collector.CollectorError("HTTP_503")
            return {"count": 900, "queries": [{"query_id": str(i)} for i in range(500)]}
        rows, meta = collector._webmaster_pages(popular, "queries")
        self.assertEqual(calls, [(0, 500), (500, 500)])
        self.assertEqual(len(rows), 500)
        self.assertFalse(meta["complete"])
        self.assertEqual(meta["issues"], ["HTTP_503"])

        offsets = []
        def analytics(offset, limit):
            offsets.append(offset)
            return {"count": 501, "text_indicator_to_statistics":
                    [{"text_indicator": {"value": "last"}}] if offset == 500 else
                    [{"text_indicator": {"value": f"query-{index}"}} for index in range(500)]}
        rows, meta = collector._webmaster_pages(analytics, "text_indicator_to_statistics")
        self.assertEqual(offsets, [0, 500])
        self.assertEqual(len(rows), 501)
        self.assertTrue(meta["complete"])

    def test_short_page_continues_and_duplicate_rows_make_result_partial(self):
        offsets = []
        def short_pages(offset, limit):
            offsets.append(offset)
            if offset == 0:
                return {"count": 4, "queries": [{"query_id": str(i)} for i in range(3)]}
            return {"count": 4, "queries": [{"query_id": "2"}, {"query_id": "3"}]}

        rows, meta = collector._webmaster_pages(short_pages, "queries")
        self.assertEqual(offsets, [0, 3])
        self.assertEqual([row["query_id"] for row in rows], ["0", "1", "2", "3"])
        self.assertFalse(meta["complete"])
        self.assertIn("DUPLICATE_ROW", meta["issues"])
        self.assertIn("ROWS_EXCEED_COUNT", meta["issues"])

    def test_pagination_cap_is_explicit(self):
        calls = []
        def too_many(offset, limit):
            calls.append(offset)
            return {"count": 4000, "queries": [{"query_id": str(i)}
                    for i in range(offset, offset + limit)]}
        rows, meta = collector._webmaster_pages(too_many, "queries")
        self.assertEqual(len(calls), collector.WEBMASTER_MAX_REQUESTS)
        self.assertEqual(len(rows), 3000)
        self.assertFalse(meta["complete"])
        self.assertIn("REQUEST_CAP", meta["issues"])

    def test_regional_requests_and_report_failure_isolation(self):
        requested = []
        def fake(url, token, **kwargs):
            if url.endswith("/user"): return {"user_id": "u"}
            if url.endswith("/hosts"): return {"hosts": [{"host_id": "h",
                "ascii_host_url": "https://shanmon74.ru/"}]}
            if "query-analytics/list" in url:
                body = kwargs["body"]
                requested.append(body)
                return {"count": 0, "text_indicator_to_statistics": []}
            if "search-queries/popular" in url:
                return {"count": 0, "queries": [], "date_from": "2026-12-01", "date_to": "2026-12-07"}
            if url.endswith("/diagnostics"): raise collector.CollectorError("HTTP_500")
            if url.endswith("/summary"): return {"sqi": 1}
            if "indexing/history" in url: return {"history": []}
            return {"verified": True, "host_data_status": "OK"}
        with patch.object(collector, "_webmaster_request", side_effect=fake):
            result = collector.collect_webmaster("fake", "2026-12-01", "2026-12-14")
        self.assertEqual([body.get("region_ids") for body in requested],
                         [None, None, [225], [225]])
        reports = result["sites"]["shanmon74.ru"]["reports"]
        self.assertEqual(reports["diagnostics"]["status"], "ERROR")
        self.assertEqual(reports["summary"]["status"], "OK")
        self.assertEqual(reports["query_analytics_russia"]["region_id"], 225)
        self.assertEqual(reports["query_analytics_all_regions"]["documented_coverage"],
                         "rolling_last_two_weeks")

    def test_combined_fixture_cli_and_baseline_site_separation(self):
        shan = {
            "status": "AVAILABLE", "host_id": "shan-host", "reports": {
                "host": {"status": "OK", "data": {"verified": True, "host_data_status": "OK"}},
                "summary": {"status": "OK", "data": {"sqi": 10, "searchable_pages": 8}},
                "diagnostics": {"status": "OK", "data": [{"type": "ROBOTS", "state": "NEW"}]},
                "indexing_history": {"status": "OK", "data": [{"date": "2026-12-01", "http_2xx": 8}]},
                "popular_queries": {"status": "OK", "data": [{"query": "tractor", "impressions": 20}]},
                "query_analytics_all_regions": {"status": "OK", "data": [{
                    "text": "tractor", "complementary_text": "/model",
                    "daily_statistics": [{"date": "2026-12-01", "impressions": 20, "ctr": 5.0}]}]},
            }}
        second = {
            "status": "AVAILABLE", "host_id": "synthetic-second-host", "reports": {
                "summary": {"status": "OK", "data": {"sqi": 4}},
                "query_analytics_russia": {"status": "OK", "data": [{
                    "text": "synthetic second query", "complementary_text": "/second",
                    "daily_statistics": [{"date": "2026-12-02", "clicks": 2}]}]},
            }}
        fixture = {"webmaster": {"status": "OK", "user_id": "wm-user",
            "available_hosts": [{"host_id": "shan-host", "url": "https://shanmon74.ru/", "verified": True}],
            "sites": {
            "shanmon74.ru": shan, "example.invalid": second}},
            "metrica": {"status": "NOT_CONFIGURED"}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.json"
            path.write_text(json.dumps(fixture), encoding="utf-8")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout), \
                 patch.object(collector, "os", wraps=collector.os) as local_os, \
                 patch.object(collector.urllib.request, "urlopen",
                              side_effect=AssertionError("network")):
                # Patch collector's module reference, not gettext's locale env.
                local_os.environ.get.side_effect = AssertionError("environment read")
                local_os.environ.__getitem__.side_effect = AssertionError("environment read")
                code = collector.main(["--adapter", "combined", "--to", "2026-12-14", "--fixture", str(path)])
            self.assertEqual(code, 0)
            bundle = json.loads(stdout.getvalue())
        bundle["sites"]["shanmon74.ru"]["metrica"] = {
            "status": "PARTIAL",
            "windows": {
                "7": {
                    "current": {"reports": {}},
                    "previous": {
                        "reports": {
                            "sources": {
                                "status": "OK",
                                "rows": [{"dimensions": ["search"], "visits": 1}],
                                "completeness": {"complete": True, "issues": []},
                            }
                        }
                    },
                    "comparison": {"status": "INSUFFICIENT_DATA"},
                }
            },
        }
        baseline.validate(bundle, True)
        rendered = baseline.render(bundle, "sha", 10)
        self.assertIn("## shanmon74.ru", rendered)
        self.assertEqual(set(bundle["sites"]), {"shanmon74.ru"})
        self.assertEqual(set(bundle["webmaster"]), {"status"})
        for value in ("wm-user", "Available Webmaster sites", "shan-host",
                      "synthetic-second-host", "example.invalid", "synthetic second query", "/second"):
            self.assertNotIn(value, rendered)
            self.assertNotIn(value, json.dumps(bundle))
        for value in ("searchable_pages", "ROBOTS", "http_2xx",
                      "tractor", "/model", "impressions"):
            self.assertIn(value, rendered)
        self.assertIn("Metrica previous period", rendered)

        # Explicit reusable multi-site collection keeps fictional data separate.
        separate = collector.combined_owner("2026-12-14", fixture,
                                            target_hosts=("shanmon74.ru", "example.invalid"))
        baseline.validate(separate, True)
        text = baseline.render(separate, "sha", 10)
        first_text, second_text = text.split("## example.invalid")
        self.assertNotIn("synthetic second query", first_text)
        self.assertNotIn("tractor", second_text)
        self.assertIn("synthetic second query", second_text)
        self.assertEqual(separate["sites"]["example.invalid"]["metrica"]["status"], "NOT_CONFIGURED")

    def test_baseline_requires_explicit_sites_and_never_renders_discovery_identifiers(self):
        for sites in ({}, {"shanmon74.ru": []}):
            with self.subTest(sites=sites), self.assertRaises(baseline.BaselineError):
                baseline.validate({"schema_version": "3.0", "dataset": "synthetic_fixture",
                                   "sites": sites}, True)
        bundle = {"schema_version": "3.0", "dataset": "synthetic_fixture",
                  "webmaster": {"status": "OK", "user_id": "synthetic-account",
                      "available_hosts": [{"url": "https://example.invalid/", "host_id": "synthetic-host"}]},
                  "sites": {"shanmon74.ru": {"webmaster": {"host_id": "synthetic-host"}}}}
        baseline.validate(bundle, True)
        text = baseline.render(bundle, "sha", 10)
        for value in ("synthetic-account", "synthetic-host", "example.invalid"):
            self.assertNotIn(value, text)

    def test_owner_counter_mapping_is_independent_per_site_without_live_io(self):
        calls = []

        def fake_suite(counter, end):
            calls.append((counter, end))
            return {"counter_id": counter, "completeness": {"complete": False},
                    "windows": {}, "status": "PARTIAL"}

        with patch.dict(os.environ, {
            "YANDEX_WEBMASTER_OAUTH_TOKEN": "synthetic-webmaster-token",
            "YANDEX_OAUTH_TOKEN": "synthetic-metrica-token",
        }, clear=True), patch.object(collector, "collect_webmaster",
                                    return_value={"status": "OK", "sites": {}}), \
             patch.object(collector, "direct_owner_suite", side_effect=fake_suite):
            result = collector.combined_owner("2026-12-14",
                target_hosts=("shanmon74.ru", "example.invalid"),
                counters={"shanmon74.ru": "111", "example.invalid": "222"})
        self.assertEqual(calls, [("111", "2026-12-14"), ("222", "2026-12-14")])
        self.assertEqual(result["sites"]["shanmon74.ru"]["metrica"]["counter_id"], "111")
        self.assertEqual(result["sites"]["example.invalid"]["metrica"]["counter_id"], "222")

    def test_default_owner_workflow_collects_shanmon_only_without_live_io(self):
        with patch.dict(os.environ, {
            "YANDEX_WEBMASTER_OAUTH_TOKEN": "synthetic",
            "YANDEX_OAUTH_TOKEN": "synthetic",
            "YANDEX_METRICA_COUNTER_ID": "111",
        }, clear=True), patch.object(collector, "collect_webmaster",
                                     return_value={"status": "OK", "sites": {}}) as webmaster, \
             patch.object(collector, "direct_owner_suite",
                          return_value={"completeness": {"complete": False}}) as metrica:
            result = collector.combined_owner("2026-12-14")
        self.assertEqual(collector.TARGET_HOSTS, ("shanmon74.ru",))
        self.assertEqual(set(result["sites"]), {"shanmon74.ru"})
        metrica.assert_called_once_with("111", "2026-12-14")
        self.assertEqual(webmaster.call_args.kwargs["target_hosts"], ("shanmon74.ru",))

    def test_explicit_fixture_metrica_is_not_duplicated_between_sites(self):
        fixture = {"webmaster": {"status": "OK", "sites": {}},
                   "metrica": {"status": "PARTIAL", "sentinel": "shanmon-only"},
                   "metrica_by_site": {"example.invalid": {
                       "status": "PARTIAL", "sentinel": "second-only"}}}
        with patch.object(collector, "direct_owner_suite", side_effect=AssertionError("live")), \
             patch.object(collector, "collect_webmaster", side_effect=AssertionError("live")):
            result = collector.combined_owner("2026-12-14", fixture,
                target_hosts=("shanmon74.ru", "example.invalid"))
        self.assertEqual(result["sites"]["shanmon74.ru"]["metrica"]["sentinel"], "shanmon-only")
        self.assertEqual(result["sites"]["example.invalid"]["metrica"]["sentinel"], "second-only")


if __name__ == "__main__":
    unittest.main()
