import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import collector


FIXTURE = Path(__file__).parent / "fixtures/suite.json"


class SuiteTests(unittest.TestCase):
    def setUp(self):
        self.payload = collector.load_fixture(FIXTURE)

    def bundle(self):
        return collector.fixture_suite(self.payload, "2026-12-08")

    def test_all_reports_and_matched_periods(self):
        result = self.bundle()
        self.assertTrue(result["completeness"]["complete"])
        self.assertEqual(result["dataset"], "synthetic_fixture")
        for days, window in result["windows"].items():
            self.assertEqual(window["comparison"]["matched_days"], int(days))
            self.assertEqual(set(window["current"]["reports"]), set(collector.REPORTS))
        window = result["windows"]["7"]
        self.assertEqual(window["current"]["requested_period"], {"from": "2026-12-02", "to": "2026-12-08"})
        self.assertEqual(window["previous"]["requested_period"], {"from": "2026-11-25", "to": "2026-12-01"})
        self.assertEqual(result["windows"]["90"]["previous"]["requested_period"],
                         {"from": "2026-06-12", "to": "2026-09-09"})

    def test_report_request_contract_and_minimization(self):
        captured = []
        def fake_get(url, token):
            query = parse_qs(urlsplit(url).query)
            captured.append(query)
            name = next(name for name, spec in collector.REPORTS.items()
                        if spec[0] == query["dimensions"][0]
                        and name not in ("daily", "goals"))
            return {"query": {"date1": "2026-12-02", "date2": "2026-12-08"},
                    "data": self.payload["reports"][name], "total_rows": 1}
        for name in ("sources", "organic", "landing_pages", "popular_pages", "devices", "geography"):
            result = collector.fetch_metrica("synthetic", "2026-12-02", "2026-12-08",
                                            "unused", report=name, get_json=fake_get)
            self.assertTrue(result["completeness"]["complete"])
            self.assertEqual(captured[-1]["offset"], ["1"])
        self.assertEqual(captured[1]["filters"], ["ym:s:trafficSource=='organic'"])
        self.assertEqual(captured[3]["metrics"], ["ym:pv:pageviews"])
        output = json.dumps(self.bundle())
        self.assertNotIn("email=", output)
        self.assertNotIn("example.invalid", output)
        self.assertNotIn("#private", output)
        self.assertNotIn("goal_name", output)
        self.assertIn("goal_123_reaches", output)

    def test_history_clips_without_fake_comparison(self):
        self.payload["history"]["from"] = "2026-12-04"
        result = self.bundle()
        window = result["windows"]["7"]
        self.assertEqual(window["current"]["collection_period"], {"from": "2026-12-04", "to": "2026-12-08"})
        self.assertIsNone(window["previous"]["collection_period"])
        self.assertEqual(window["comparison"]["status"], "INSUFFICIENT_DATA")
        self.assertIsNone(window["comparison"]["matched_days"])
        self.assertFalse(result["completeness"]["complete"])

    def test_unknown_history_collects_available_periods_and_preserves_partial_rows(self):
        requests = []
        def fetch(name, start, finish, goal_ids):
            requests.append((name, start, finish))
            return {
                "source": "yandex_metrica", "dataset": "synthetic_fixture",
                "metadata": {"counter_id": "synthetic"},
                "available_period": {"from": start, "to": finish},
                "rows": [{"dimensions": ["organic"], "visits": None, "users": 2, "pageviews": 4}],
                "completeness": {"complete": True, "issues": []},
            }
        result = collector.collect_metrica_suite(
            end="2026-12-08", history_from=None, history_to=None, history_evidence=None,
            goals=[], fetch_report=fetch, counter_id="synthetic")
        self.assertEqual(result["history"]["status"], "UNKNOWN")
        self.assertTrue(any(name == "sources" and finish == "2026-12-08" for name, _, finish in requests))
        source = result["windows"]["7"]["current"]["reports"]["sources"]
        self.assertEqual(source["rows"][0]["visits"], None)
        self.assertEqual(source["status"], "OK")
        self.assertEqual(result["windows"]["7"]["current"]["status"], "INSUFFICIENT_DATA")
        self.assertFalse(result["completeness"]["complete"])

    def test_history_to_excludes_incomplete_day(self):
        self.payload["history"]["to"] = "2026-12-07"
        result = self.bundle()
        self.assertEqual(result["windows"]["7"]["current"]["collection_period"]["to"], "2026-12-07")
        self.assertFalse(result["completeness"]["complete"])

    def test_no_goals_and_unknown_goals_are_distinct(self):
        self.payload["goals"] = []
        result = self.bundle()
        self.assertTrue(result["completeness"]["complete"])
        self.assertEqual(result["windows"]["7"]["current"]["reports"]["goals"]["status"], "NO_EXISTING_GOALS")
        self.payload.pop("goals")
        result = self.bundle()
        self.assertFalse(result["completeness"]["complete"])
        self.assertEqual(result["windows"]["7"]["current"]["reports"]["goals"]["status"], "UNKNOWN")

    def test_unknown_goals_do_not_request_goals_but_other_reports_are_collected(self):
        calls = []
        def fetch(name, start, finish, goal_ids):
            calls.append(name)
            return {"source": "yandex_metrica", "dataset": "synthetic_fixture",
                    "metadata": {"counter_id": "synthetic"},
                    "available_period": {"from": start, "to": finish},
                    "rows": [{"dimensions": ["organic"], "visits": 12, "users": 8, "pageviews": 16}],
                    "completeness": {"complete": True, "issues": []}}
        result = collector.collect_metrica_suite(
            end="2026-12-08", history_from="2026-01-01", history_to="2026-12-08",
            history_evidence="fixture bounds", goals=None, fetch_report=fetch,
            counter_id="synthetic")
        self.assertNotIn("goals", calls)
        self.assertIn("sources", calls)
        self.assertIn("organic", calls)
        self.assertEqual(result["windows"]["7"]["current"]["reports"]["goals"]["status"], "UNKNOWN")
        self.assertTrue(result["windows"]["7"]["current"]["reports"]["sources"]["rows"])

    def test_goal_names_not_retained_and_multiple_existing_ids(self):
        self.payload["goals"] = [{"id": 123, "name": "PRIVATE_NAME"}, {"id": 456, "name": "PRIVATE_NAME"}]
        self.payload["reports"]["goals"][0]["metrics"] = [5, 0]
        result = self.bundle()
        self.assertTrue(result["completeness"]["complete"])
        self.assertNotIn("PRIVATE_NAME", json.dumps(result))
        self.assertEqual(result["existing_goal_ids"], [123, 456])

    def test_api_failure_is_bounded_and_other_reports_survive(self):
        self.payload["failures"] = [{"report": "devices"}]
        result = self.bundle()
        reports = result["windows"]["7"]["current"]["reports"]
        self.assertEqual(reports["devices"]["status"], "ERROR")
        self.assertEqual(reports["sources"]["status"], "OK")
        self.assertFalse(result["completeness"]["complete"])

    def test_empty_and_low_volume_insufficient(self):
        self.payload["reports"]["sources"] = []
        self.assertFalse(self.bundle()["completeness"]["complete"])
        self.payload["reports"]["sources"] = [{"dimensions": [{"name": "direct"}], "metrics": [3, 2, 4]}]
        result = self.bundle()
        period = result["windows"]["7"]["current"]
        self.assertEqual(period["reports"]["sources"]["rows"][0]["visits"], 3)
        self.assertTrue(any("evidence floor" in issue for issue in period["issues"]))
        self.assertEqual(period["status"], "INSUFFICIENT_DATA")

    def test_sampled_rounded_period_mismatch_and_invalid_metrics(self):
        base = {"query": {"date1": "2026-12-02", "date2": "2026-12-08"},
                "data": self.payload["reports"]["sources"], "total_rows": 1}
        for field in ("sampled", "total_rows_rounded"):
            with self.subTest(field=field):
                with patch("collector._get_json", return_value={**base, field: True}):
                    result = collector.fetch_metrica("x", "2026-12-02", "2026-12-08", "unused", report="sources")
                self.assertFalse(result["completeness"]["complete"])
        def wrong_period(name, start, end, ids):
            result = collector.normalize_metrica(base, start, end)
            return result
        result = collector.collect_metrica_suite(
            end="2026-12-08", history_from="2026-01-01", history_to="2026-12-08",
            history_evidence="synthetic", goals=[], fetch_report=wrong_period)
        self.assertFalse(result["completeness"]["complete"])
        for value in (None, float("nan"), -1, "100"):
            malformed = copy.deepcopy(base)
            malformed["data"][0]["metrics"][0] = value
            with patch("collector._get_json", return_value=malformed):
                report = collector.fetch_metrica("x", "2026-12-02", "2026-12-08", "unused", report="sources")
            self.assertFalse(report["completeness"]["complete"])

    def test_transport_errors_do_not_echo_sensitive_details(self):
        def fail(*args, **kwargs):
            raise URLError("PRIVATE_DETAIL")
        with self.assertRaises(collector.CollectorError) as caught:
            collector._get_json("https://example.invalid", "unused", opener=fail)
        self.assertNotIn("PRIVATE_DETAIL", str(caught.exception))
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'{"errors":[{"message":"PRIVATE_DETAIL"}]}'
        with self.assertRaisesRegex(collector.CollectorError, "error object"):
            collector._get_json("https://example.invalid", "unused", opener=lambda *a, **k: Response())
        for code in (401, 403, 429, 500):
            def http_fail(*a, **k):
                raise HTTPError("https://example.invalid", code, "PRIVATE_DETAIL", {}, None)
            with self.assertRaisesRegex(collector.CollectorError, f"HTTP {code}") as caught:
                collector._get_json("https://example.invalid", "unused", opener=http_fail)
            self.assertNotIn("PRIVATE_DETAIL", str(caught.exception))
        for body in (b"<invalid-json>", b"[]"):
            with patch.object(Response, "read", return_value=body):
                with self.assertRaises(collector.CollectorError):
                    collector._get_json("https://example.invalid", "unused", opener=lambda *a, **k: Response())

    def test_goal_metrics_and_daily_date_contract(self):
        requests = []
        def fake_get(url, token):
            requests.append(parse_qs(urlsplit(url).query))
            return {"query": {"date1": "2026-12-02", "date2": "2026-12-08"},
                    "total_rows": 1,
                    "data": [{"dimensions": [{"name": "2026-12-08"}], "metrics": [5, 0]}]}
        result = collector.fetch_metrica("x", "2026-12-02", "2026-12-08", "unused",
                                        report="goals", goal_ids=(123, 456), get_json=fake_get)
        self.assertEqual(requests[0]["metrics"], ["ym:s:goal123reaches,ym:s:goal456reaches"])
        self.assertEqual(result["rows"][0]["goal_456_reaches"], 0)
        bad_day = {"query": {"date1": "2026-12-02", "date2": "2026-12-08"}, "total_rows": 1,
                   "data": [{"dimensions": [{"name": "2026-11-01"}], "metrics": [5, 4, 6]}]}
        result = collector.fetch_metrica("x", "2026-12-02", "2026-12-08", "unused", report="daily",
                                        get_json=lambda *a: bad_day)
        self.assertFalse(result["completeness"]["complete"])

    def test_suite_cli_does_not_read_environment_or_network(self):
        with patch("collector.os.getenv", side_effect=AssertionError("environment read")), \
             patch("collector.urllib.request.urlopen", side_effect=AssertionError("network")), \
             patch("sys.stdout", new_callable=io.StringIO) as stdout:
            code = collector.main(["--adapter", "metrica-suite", "--to", "2026-12-08", "--fixture", str(FIXTURE)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["schema_version"], "2.0")
        with patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as caught:
                collector.main(["--adapter", "metrica-suite", "--to", "2026-12-08"])
        self.assertEqual(caught.exception.code, 2)

    def test_owner_cli_without_owner_input_uses_existing_token_and_mocked_transport(self):
        response = {"query": {"date1": "2026-12-02", "date2": "2026-12-08"},
                    "data": [{"dimensions": [{"name": "organic"}], "metrics": [12, 8, 16]}],
                    "total_rows": 1}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict("os.environ", {"YANDEX_OAUTH_TOKEN": "synthetic-token"}, clear=True), \
             patch("collector.fetch_metrica", return_value=collector.normalize_metrica(
                 response, "2026-12-02", "2026-12-08")) as fetch, \
             patch("collector.__file__", str(Path(tmp) / "collector.py")), \
             patch("sys.stdout", new_callable=io.StringIO) as stdout:
            code = collector.main(["--adapter", "metrica-suite", "--counter-id", "12345",
                                   "--to", "2026-12-08", "--snapshot"])
            self.assertEqual(code, 3)  # Unknown history is saved, never promoted.
            fetch.assert_called()
            receipt = json.loads(stdout.getvalue())
            self.assertFalse(receipt["last_success_updated"])
            self.assertTrue((Path(tmp) / "output" / receipt["snapshot"]).exists())

    def test_snapshots_retention_and_atomic_failure(self):
        good = self.bundle()
        with tempfile.TemporaryDirectory() as tmp, patch("collector.__file__", str(Path(tmp) / "collector.py")):
            output = Path(tmp) / "output"
            first = collector.write_snapshot(good, output)
            latest = output / first["last_success"]
            original = latest.read_bytes()
            self.assertTrue(first["last_success_updated"])
            for kind in ("empty", "error", "partial", "sampled", "unknown", "low"):
                with self.subTest(kind=kind):
                    self.payload = collector.load_fixture(FIXTURE)
                    if kind == "empty": self.payload["reports"]["sources"] = []
                    if kind == "error": self.payload["failures"] = [{"report": "devices"}]
                    if kind == "partial": self.payload["history"]["from"] = "2026-12-01"
                    if kind == "sampled": self.payload["sampled"] = True
                    if kind == "unknown": self.payload.pop("history")
                    if kind == "low": self.payload["reports"]["sources"][0]["metrics"] = [3, 2, 4]
                    receipt = collector.write_snapshot(self.bundle(), output)
                    self.assertFalse(receipt["last_success_updated"])
                    self.assertEqual(latest.read_bytes(), original)
                    self.assertTrue((output / receipt["snapshot"]).exists())
            real_replace = collector.os.replace
            calls = []
            def fail_promotion(src, dst):
                calls.append(dst)
                if Path(dst) == latest:
                    raise OSError("synthetic disk failure")
                return real_replace(src, dst)
            with patch("collector.os.replace", side_effect=fail_promotion):
                with self.assertRaises(OSError):
                    collector.write_snapshot(good, output)
            self.assertEqual(latest.read_bytes(), original)
            self.assertFalse(list(output.glob(".snapshot-*")))
            self.assertEqual(len(calls), 2)
            self.assertFalse((output / "last-success.json").exists())

    def test_snapshot_rejects_unrelated_output(self):
        with self.assertRaises(collector.CollectorError):
            collector.write_snapshot(self.bundle(), Path("reports"))


if __name__ == "__main__":
    unittest.main()
