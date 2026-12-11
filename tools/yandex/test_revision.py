import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import collector


FIXTURE = Path(__file__).parent / "fixtures/suite.json"


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.payload = collector.load_fixture(FIXTURE)
        self.owner_input = {
            "source": "yandex_metrica", "dataset": "owner_provided", "counter_id": "101",
            "history": {"from": "2026-01-01", "to": "2026-12-08", "evidence": "synthetic owner input"},
            "goals": [{"id": 123}], "goals_evidence": "synthetic existing-goal export",
        }

    def mock_api(self, url, token):
        self.assertEqual(token, "mock-owner-token")
        query = parse_qs(urlsplit(url).query)
        dim = query["dimensions"][0]
        if dim == "ym:s:date":
            name = "goals" if "goal" in query["metrics"][0] else "daily"
        else:
            name = next(k for k, spec in collector.REPORTS.items() if spec[0] == dim)
        rows = copy.deepcopy(self.payload["reports"][name])
        if name in ("daily", "goals"):
            rows[0]["dimensions"][0]["name"] = query["date2"][0]
        return {"query": {"date1": query["date1"][0], "date2": query["date2"][0]},
                "data": rows, "total_rows": len(rows), "sampled": False}

    def owner_bundle(self):
        with patch("collector.os.environ.get", return_value="mock-owner-token"), \
             patch("collector._get_json", side_effect=self.mock_api):
            return collector.owner_suite(self.owner_input, "2026-12-08")

    def test_owner_cli_binds_all_get_reports_under_mocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "owner-input.json"
            config.write_text(json.dumps(self.owner_input))
            with patch("collector.os.environ.get", return_value="mock-owner-token"), \
                 patch("collector._get_json", side_effect=self.mock_api) as get, \
                 patch("collector.urllib.request.urlopen", side_effect=AssertionError("real network")), \
                 patch("collector.__file__", str(Path(tmp) / "collector.py")), \
                 patch("sys.stdout", new_callable=io.StringIO) as stdout:
                code = collector.main(["--adapter", "metrica-suite", "--to", "2026-12-08",
                                       "--owner-input", str(config), "--snapshot"])
            self.assertEqual(code, 0)
            self.assertEqual(get.call_count, 48)
            receipt = json.loads(stdout.getvalue())
            output = Path(tmp) / "output"
            bundle = json.loads((output / receipt["snapshot"]).read_text())
            self.assertEqual(bundle["counter_id"], "101")
            self.assertEqual(bundle["dataset"], "owner_provided")
            self.assertTrue(bundle["completeness"]["complete"])
            self.assertIn("owner_provided-101", receipt["last_success"])
            for call in get.call_args_list:
                self.assertTrue(call.args[0].startswith(collector.METRICA_URL + "?"))
                self.assertEqual(parse_qs(urlsplit(call.args[0]).query)["ids"], ["101"])

    def test_owner_transport_is_get_only_and_errors_save_incomplete_attempt(self):
        # Exercise the actual _get_json boundary, but replace urlopen entirely.
        requests = []
        class Response:
            def __init__(self, value): self.value = value
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return json.dumps(self.value).encode()
        def fake_open(request, timeout):
            requests.append(request)
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "OAuth mock-owner-token")
            return Response(self.mock_api(request.full_url, "mock-owner-token"))
        with patch("collector.os.environ.get", return_value="mock-owner-token"), \
             patch("collector.urllib.request.urlopen", side_effect=fake_open):
            bundle = collector.owner_suite(self.owner_input, "2026-12-08")
        self.assertEqual(len(requests), 48)
        self.assertTrue(bundle["completeness"]["complete"])

    def test_owner_requires_explicit_identity_goals_evidence_and_token(self):
        for field in ("source", "dataset", "counter_id"):
            payload = copy.deepcopy(self.owner_input)
            payload.pop(field)
            with self.assertRaises(collector.CollectorError), patch("collector._get_json") as get:
                collector.owner_suite(payload, "2026-12-08")
            get.assert_not_called()
        with patch("collector.os.environ.get", return_value=None), patch("collector._get_json") as get:
            with self.assertRaises(collector.CollectorError):
                collector.owner_suite(self.owner_input, "2026-12-08")
        get.assert_not_called()
        self.owner_input.pop("goals_evidence")
        bundle = self.owner_bundle()
        self.assertFalse(bundle["completeness"]["complete"])
        self.assertEqual(bundle["windows"]["7"]["current"]["reports"]["goals"]["status"], "UNKNOWN")
        self.assertFalse(bundle["windows"]["7"]["current"]["reports"]["goals"]["completeness"]["complete"])

    def test_counter_dataset_and_source_namespaces_and_reject_relabel(self):
        fixture = collector.fixture_suite(self.payload, "2026-12-08")
        owner_a = self.owner_bundle()
        self.owner_input["counter_id"] = "202"
        owner_b = self.owner_bundle()
        with tempfile.TemporaryDirectory() as tmp, patch("collector.__file__", str(Path(tmp) / "collector.py")):
            output = Path(tmp) / "output"
            a = collector.write_snapshot(owner_a, output)
            original = (output / a["last_success"]).read_bytes()
            b = collector.write_snapshot(owner_b, output)
            f = collector.write_snapshot(fixture, output)
            self.assertEqual(len({a["last_success"], b["last_success"], f["last_success"]}), 3)
            self.assertEqual((output / a["last_success"]).read_bytes(), original)
            for source, dataset in (("foreign_source", "owner_provided"), ("yandex_metrica", "unrecognized")):
                bad = copy.deepcopy(owner_a)
                bad.update(source=source, dataset=dataset)
                with self.assertRaises(collector.CollectorError):
                    collector.write_snapshot(bad, output)
            mixed = copy.deepcopy(owner_a)
            mixed["windows"]["7"]["current"]["reports"]["devices"]["metadata"]["counter_id"] = "202"
            with self.assertRaises(collector.CollectorError):
                collector.write_snapshot(mixed, output)
            relabeled = copy.deepcopy(fixture)
            relabeled.update(dataset="owner_provided", counter_id="101")
            with self.assertRaises(collector.CollectorError):
                collector.write_snapshot(relabeled, output)
            # Review reproduction: relabel all metadata too; per-report dataset still
            # identifies the fixture and must forbid promotion.
            for window in relabeled["windows"].values():
                for side in ("current", "previous"):
                    for report in window[side]["reports"].values():
                        if "metadata" in report:
                            report["metadata"]["counter_id"] = "101"
            with self.assertRaises(collector.CollectorError):
                collector.write_snapshot(relabeled, output)

    def test_mixed_report_identity_cannot_complete_collection(self):
        def mixed(name, start, end, ids):
            return collector.fetch_metrica("202", start, end, "mock-owner-token", report=name,
                                          goal_ids=ids, get_json=self.mock_api)
        bundle = collector.collect_metrica_suite(
            end="2026-12-08", history_from="2026-01-01", history_to="2026-12-08",
            history_evidence="synthetic", goals=[], fetch_report=mixed, fixture=False, counter_id="101")
        self.assertFalse(bundle["completeness"]["complete"])
        self.assertEqual(bundle["windows"]["7"]["current"]["reports"]["sources"]["completeness"]["issues"],
                         ["REPORT_IDENTITY_MISMATCH"])

    def test_malformed_nested_bodies_are_isolated_and_snapshotted(self):
        malformed = [
            {"query": None, "data": [], "total_rows": 0},
            {"query": [], "data": [], "total_rows": 0},
            {"query": {"date1": None, "date2": {}}, "data": [], "total_rows": 0},
            {"query": None, "data": None, "total_rows": 0},
            {"query": None, "data": [{"dimensions": None, "metrics": {}}], "total_rows": 1},
            {"query": None, "data": [], "total_rows": {"invalid": 0}},
            {"query": None, "data": [], "total_rows": 0.1},
            {"error": {"message": "PRIVATE_DETAILS"}},
        ]
        for body in malformed:
            with self.subTest(body=body):
                def api(url, token):
                    query = parse_qs(urlsplit(url).query)
                    return copy.deepcopy(body) if query["dimensions"] == ["ym:s:deviceCategory"] else self.mock_api(url, token)
                with patch("collector.os.environ.get", return_value="mock-owner-token"), \
                     patch("collector._get_json", side_effect=api):
                    bundle = collector.owner_suite(self.owner_input, "2026-12-08")
                reports = bundle["windows"]["7"]["current"]["reports"]
                self.assertEqual(reports["devices"]["status"], "ERROR")
                self.assertEqual(reports["sources"]["status"], "OK")
                with tempfile.TemporaryDirectory() as tmp, patch("collector.__file__", str(Path(tmp) / "collector.py")):
                    receipt = collector.write_snapshot(bundle, Path(tmp) / "output")
                    self.assertFalse(receipt["last_success_updated"])
                    self.assertTrue((Path(tmp) / "output" / receipt["snapshot"]).exists())
                self.assertNotIn("PRIVATE_DETAILS", json.dumps(bundle))

    def goal_fetch(self, count, mode=None):
        requests = []
        def api(url, token):
            query = parse_qs(urlsplit(url).query)
            metrics = query["metrics"][0].split(",")
            requests.append(query)
            self.assertLessEqual(len(metrics), 20)
            batch_two = "ym:s:goal21reaches" in metrics
            if mode == "failure" and batch_two:
                raise collector.CollectorError("sensitive exception")
            day = "2026-12-07" if mode == "different_rows" and batch_two else "2026-12-08"
            start = "2026-12-03" if mode == "period" and batch_two else "2026-12-02"
            return {"query": {"date1": start, "date2": "2026-12-08"},
                    "data": [{"dimensions": [{"name": day}], "metrics": [int(m[9:-7]) for m in metrics]}],
                    "total_rows": 1, "sampled": mode == "sampled" and batch_two}
        result = collector.fetch_metrica("101", "2026-12-02", "2026-12-08", "unused",
                                        report="goals", goal_ids=tuple(range(1, count + 1)), get_json=api)
        return result, requests

    def test_goal_batches_20_21_41_merge_by_date_and_goal_id(self):
        for count, batches in ((20, 1), (21, 2), (41, 3)):
            with self.subTest(count=count):
                result, requests = self.goal_fetch(count)
                self.assertEqual(len(requests), batches)
                self.assertTrue(result["completeness"]["complete"])
                self.assertEqual(len(result["metrics"]), count)
                self.assertEqual(result["rows"][0][f"goal_{count}_reaches"], count)
                self.assertEqual(result["completeness"]["request_cap"], 10 * batches)

    def test_goal_batch_failure_dates_period_and_sampling_stay_partial(self):
        for mode in ("failure", "different_rows", "period", "sampled"):
            with self.subTest(mode=mode):
                result, requests = self.goal_fetch(21, mode)
                self.assertEqual(len(requests), 2)
                self.assertFalse(result["completeness"]["complete"])
                if mode in ("failure", "different_rows"):
                    first = next(r for r in result["rows"] if r["dimensions"] == ["2026-12-08"])
                    self.assertEqual(first["goal_1_reaches"], 1)
                    self.assertIsNone(first["goal_21_reaches"])

    def test_goal_batch_pagination_and_fixture_router(self):
        payload = copy.deepcopy(self.payload)
        payload["goals"] = [{"id": i} for i in range(1, 42)]
        payload["reports"]["goals"][0]["metrics"] = list(range(1, 42))
        bundle = collector.fixture_suite(payload, "2026-12-08")
        self.assertTrue(bundle["completeness"]["complete"])
        goals = bundle["windows"]["7"]["current"]["reports"]["goals"]
        self.assertEqual(goals["metadata"]["goal_batches"], 3)
        self.assertEqual(goals["rows"][0]["goal_41_reaches"], 41)
        with patch("collector._get_json") as get:
            with self.assertRaises(collector.CollectorError):
                collector.fetch_metrica("101", "2026-12-02", "2026-12-08", "unused", report="goals",
                                        goal_ids=tuple(range(1, 1002)))
            get.assert_not_called()

    def test_goal_batch_pagination_keeps_partial_values_without_filling_zero(self):
        requests = []
        def api(url, token):
            query = parse_qs(urlsplit(url).query)
            metrics = query["metrics"][0].split(",")
            offset = int(query["offset"][0])
            requests.append((metrics, offset))
            if "ym:s:goal21reaches" in metrics and offset == 2:
                raise collector.CollectorError("synthetic page-two failure")
            return {"query": {"date1": "2026-12-02", "date2": "2026-12-08"},
                    "data": [{"dimensions": [{"name": "2026-12-07" if offset == 1 else "2026-12-08"}],
                              "metrics": [5] * len(metrics)}], "total_rows": 2}
        result = collector.fetch_metrica("101", "2026-12-02", "2026-12-08", "unused",
                                        report="goals", goal_ids=tuple(range(1, 22)), get_json=api)
        self.assertEqual([offset for metrics, offset in requests], [1, 2, 1, 2])
        self.assertFalse(result["completeness"]["complete"])
        self.assertEqual(result["completeness"]["pages_requested"], 4)
        self.assertEqual(result["completeness"]["request_cap"], 20)
        self.assertEqual(result["rows"][0]["goal_21_reaches"], 5)
        self.assertIsNone(result["rows"][1]["goal_21_reaches"])

    def test_goal_batches_reject_ambiguous_duplicate_dates(self):
        def api(url, token):
            query = parse_qs(urlsplit(url).query)
            metrics = query["metrics"][0].split(",")
            return {"query": {"date1": "2026-12-02", "date2": "2026-12-08"}, "total_rows": 2,
                    "data": [{"dimensions": [{"name": "2026-12-08", "id": id_value}],
                              "metrics": [5] * len(metrics)} for id_value in ("a", "b")]}
        result = collector.fetch_metrica("101", "2026-12-02", "2026-12-08", "unused",
                                        report="goals", goal_ids=tuple(range(1, 22)), get_json=api)
        self.assertFalse(result["completeness"]["complete"])
        self.assertTrue(any("duplicate normalized" in issue
                            for batch in result["completeness"]["batches"] for issue in batch["issues"]))


if __name__ == "__main__":
    unittest.main()
