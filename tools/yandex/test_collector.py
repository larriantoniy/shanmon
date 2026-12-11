import json
import subprocess
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch

from collector import CollectorError, _get_json, fetch_metrica, fetch_webmaster, normalize_metrica, normalize_webmaster


ROOT = Path(__file__).parent


class NormalizeTests(unittest.TestCase):
    def test_metrica_fixture_shape(self):
        data = json.loads((ROOT / "fixtures/metrica.json").read_text())
        normalized = normalize_metrica(data, "2026-12-01", "2026-12-07")
        self.assertEqual(normalized["source"], "yandex_metrica")
        self.assertEqual(normalized["rows"][0], {
            "dimensions": ["organic"], "visits": 120, "users": 95, "pageviews": 210
        })

    def test_webmaster_ctr_derived_and_zero_safe(self):
        data = json.loads((ROOT / "fixtures/webmaster.json").read_text())
        rows = normalize_webmaster(data, "2026-12-01", "2026-12-07")["rows"]
        self.assertAlmostEqual(rows[0]["ctr"], 0.08)
        self.assertIsNone(rows[1]["ctr"])


class NetworkBoundaryTests(unittest.TestCase):
    def test_metrica_uses_read_only_get_and_auth_header(self):
        response_body = json.dumps({"query": {"id": 1}, "data": []}).encode()
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return response_body
        def fake_open(request, timeout):
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "OAuth fixture-token")
            return Response()
        _get_json("https://example.invalid", "fixture-token", opener=fake_open)
        with patch("collector._get_json", return_value={"query": {"id": 1}, "data": []}) as get_json:
            fetch_metrica("1", "2026-12-01", "2026-12-07", "fixture-token")
        self.assertIn("date1=2026-12-01", get_json.call_args.args[0])

    def test_metrica_paginates_deduplicates_and_marks_overlap(self):
        pages = [
            json.loads((ROOT / "fixtures/pagination/metrica-page-1.json").read_text()),
            json.loads((ROOT / "fixtures/pagination/metrica-page-2-overlap.json").read_text()),
        ]
        with patch("collector._get_json", side_effect=pages) as get_json:
            result = fetch_metrica("107081419", "2026-12-01", "2026-12-07", "fixture-token")
        offsets = [int(call.args[0].split("offset=")[1].split("&")[0]) for call in get_json.call_args_list]
        self.assertEqual(offsets, [1, 3])
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(result["completeness"]["duplicates_removed"], 1)
        self.assertFalse(result["completeness"]["complete"])
        self.assertEqual(result["available_period"], {"from": "2026-12-01", "to": "2026-12-07"})

    def test_webmaster_paginates_using_documented_response_shape(self):
        pages = [
            json.loads((ROOT / "fixtures/pagination/webmaster-page-1.json").read_text()),
            json.loads((ROOT / "fixtures/pagination/webmaster-page-2.json").read_text()),
        ]
        with patch("collector._get_json", side_effect=pages) as get_json:
            result = fetch_webmaster("host-id", "123", "2026-12-01", "2026-12-07", "fixture-token")
        offsets = [int(call.args[0].split("offset=")[1].split("&")[0]) for call in get_json.call_args_list]
        self.assertEqual(offsets, [0, 2])
        self.assertEqual(len(result["rows"]), 3)
        self.assertTrue(result["completeness"]["complete"])
        self.assertEqual(result["available_period"], {"from": "2026-12-03", "to": "2026-12-07"})
        self.assertIn("date_from=2026-12-01", get_json.call_args_list[0].args[0])

    def test_initial_http_error_is_sanitized(self):
        error = HTTPError("https://example.invalid", 403, "Forbidden", {}, None)
        def fail_request(*args, **kwargs):
            raise error
        with self.assertRaisesRegex(CollectorError, "HTTP 403"):
            _get_json("https://example.invalid", "do-not-print-token", opener=fail_request)

    def test_partial_page_error_keeps_rows_and_marks_incomplete(self):
        first_page = json.loads((ROOT / "fixtures/pagination/metrica-page-1.json").read_text())
        with patch("collector._get_json", side_effect=[first_page, CollectorError("temporary failure")]):
            result = fetch_metrica("107081419", "2026-12-01", "2026-12-07", "fixture-token")
        self.assertEqual(len(result["rows"]), 2)
        self.assertFalse(result["completeness"]["complete"])
        self.assertEqual(result["completeness"]["pages_requested"], 2)
        self.assertTrue(any("temporary failure" in issue for issue in result["completeness"]["issues"]))

    def test_request_cap_marks_truncated_result(self):
        first_page = json.loads((ROOT / "fixtures/pagination/metrica-page-1.json").read_text())
        with patch("collector.METRICA_MAX_REQUESTS", 1), patch("collector._get_json", return_value=first_page):
            result = fetch_metrica("107081419", "2026-12-01", "2026-12-07", "fixture-token")
        self.assertEqual(result["completeness"]["pages_requested"], 1)
        self.assertFalse(result["completeness"]["complete"])
        self.assertTrue(any("request cap reached" in issue for issue in result["completeness"]["issues"]))

    def test_webmaster_long_range_fails_before_network(self):
        with patch("collector._get_json") as get_json:
            with self.assertRaises(CollectorError):
                fetch_webmaster("host", "user", "2026-09-01", "2026-11-30", "unused")
            get_json.assert_not_called()

    def test_fixture_cli_is_offline_and_emits_versioned_json(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "collector.py"), "--adapter", "metrica",
             "--from", "2026-12-01", "--to", "2026-12-07",
             "--fixture", str(ROOT / "fixtures/metrica.json")],
            check=True, capture_output=True, text=True,
        )
        output = json.loads(result.stdout)
        self.assertEqual(output["schema_version"], "1.1")
        self.assertEqual(output["source"], "yandex_metrica")


if __name__ == "__main__":
    unittest.main()
