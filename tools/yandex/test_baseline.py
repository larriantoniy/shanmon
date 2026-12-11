import json
import tempfile
import unittest
from pathlib import Path

import baseline


def bundle(**overrides):
    document = {
        "schema_version": "2.0",
        "source": "yandex_metrica",
        "dataset": "owner_provided",
        "counter_id": "101",  # Synthetic owner-contract test identity, not an account.
        "collected_at": "2026-12-09T00:00:00+00:00",
        "history": {"from": "2026-01-01", "to": "2026-12-08", "evidence": "owner evidence", "status": "KNOWN"},
        "existing_goal_ids": [1],
        "completeness": {"complete": True, "status": "OK"},
        "windows": {},
    }
    for name in baseline.WINDOWS:
        document["windows"][name] = {
            "current": {
                "collection_period": {"from": "2026-12-02", "to": "2026-12-08"},
                "status": "OK",
                "reports": {
                    "sources": {
                        "status": "OK",
                        "rows": [{"dimensions": ["organic"], "visits": 3, "users": 3, "pageviews": 4}],
                        "completeness": {"complete": True, "issues": []},
                    },
                    "goals": {
                        "status": "OK",
                        "rows": [{"dimensions": ["2026-12-08"], "goal_1_reaches": None}],
                        "completeness": {"complete": True, "issues": []},
                    },
                },
            },
            "previous": {
                "collection_period": {"from": "2026-11-25", "to": "2026-12-01"},
                "status": "OK",
                "reports": {
                    "sources": {
                        "status": "OK",
                        "rows": [{"dimensions": ["organic"], "visits": 3, "users": 3, "pageviews": 4}],
                        "completeness": {"complete": True, "issues": []},
                    },
                },
            },
            "comparison": {"status": "OK", "matched_days": int(name)},
        }
    document.update(overrides)
    return document


class BaselineTests(unittest.TestCase):
    def run_render(self, document, *extra):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "bundle.json"
        out = Path(directory.name) / "baseline.md"
        source.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
        code = baseline.main(["--bundle", str(source), "--out", str(out), *extra])
        return code, out

    def test_owner_bundle_renders_without_inventing_zeros(self):
        code, out = self.run_render(bundle())
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("counter 101", text)
        self.assertIn("Users are not additive", text)
        self.assertIn("| 2026-12-08 | null |", text)
        self.assertNotIn("SYNTHETIC FIXTURE", text)

    def test_synthetic_requires_explicit_flag(self):
        code, _ = self.run_render(bundle(dataset="synthetic_fixture", counter_id="synthetic"))
        self.assertEqual(code, 2)

    def test_synthetic_render_is_clearly_marked(self):
        code, out = self.run_render(bundle(dataset="synthetic_fixture", counter_id="synthetic"), "--allow-synthetic")
        self.assertEqual(code, 0)
        self.assertIn("SYNTHETIC FIXTURE — NOT ANALYTICS", out.read_text(encoding="utf-8"))

    def test_owner_partial_bundle_renders_unknowns_and_returned_rows(self):
        partial = bundle(
            existing_goal_ids=[],
            completeness={"complete": False, "status": "INSUFFICIENT_DATA"},
            history={"from": None, "to": None, "evidence": None, "status": "UNKNOWN"},
        )
        for window in partial["windows"].values():
            window["current"]["status"] = "INSUFFICIENT_DATA"
            window["current"]["reports"]["sources"]["status"] = "INSUFFICIENT_DATA"
            window["current"]["reports"]["sources"]["rows"][0]["visits"] = None
            window["current"]["reports"]["goals"] = {
                "status": "UNKNOWN", "rows": [],
                "completeness": {"complete": False, "issues": ["goals not evidenced"]},
            }
        code, out = self.run_render(partial)
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("UNKNOWN", text)
        self.assertIn("| existing_goal_ids | UNKNOWN |", text)
        self.assertIn("INSUFFICIENT_DATA", text)
        self.assertIn("organic", text)
        self.assertIn("| organic | null |", text)

    def test_unsupported_schema_is_rejected(self):
        code, _ = self.run_render(bundle(schema_version="3.0"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
