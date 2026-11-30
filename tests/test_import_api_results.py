import csv
import json
import tempfile
import unittest
from pathlib import Path

from src.import_api_results import import_results


class TestImportApiResults(unittest.TestCase):
    def test_imports_result_and_unplaced_rows_without_inventing_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "race_results_manifest.json").write_text(json.dumps({
                "retrieved_at": "2026-11-30T04:05:30+00:00",
                "total_requests": 2,
                "results": [{"race_id": "rc_ABC123", "course": "Carlisle", "region": "GB", "file": "race.json"}],
            }))
            (root / "race.json").write_text(json.dumps({
                "meta": {"plan": "free"},
                "data": {
                    "race_id": "rc_ABC123", "date": "2026-11-29", "course": "Carlisle", "off_time": "12:30:00",
                    "result": [{"position": 1, "horse_id": "hs_1", "horse": "Winner", "run_status": "ran", "sp": None}],
                    "unplaced": [
                        {"position": None, "horse_id": "hs_2", "horse": "Faller", "run_status": "ran", "casualty": "Fell", "sp": None},
                        {"position": None, "horse_id": "hs_4", "horse": "Pulled", "run_status": "ran", "casualty": "PulledUp", "sp": None},
                        {"position": None, "horse_id": "hs_3", "horse": "Nonrunner", "run_status": "non_runner", "casualty": None, "sp": None},
                    ],
                },
            }))
            output = root / "staging.csv"
            counts = import_results(root, output)
            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[0]["finish_position"], "1")
            self.assertEqual(rows[0]["odds_decimal"], "")
            self.assertEqual(rows[0]["official_rating"], "")
            self.assertEqual(rows[1]["source_finish_code"], "F")
            self.assertEqual(rows[2]["source_finish_code"], "PU")
            self.assertEqual(rows[3]["runner_status"], "NON_RUNNER")
            self.assertEqual(rows[3]["source_finish_code"], "NR")
            self.assertTrue(all(row["result_status"] == "UNVERIFIED" for row in rows))
            self.assertEqual(counts["runner_records"], 4)
            self.assertEqual(counts["records_from_unplaced"], 3)

    def test_rejects_race_identity_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "race_results_manifest.json").write_text(json.dumps({
                "results": [{"race_id": "rc_ABC123", "course": "Carlisle", "region": "GB", "file": "race.json"}],
            }))
            (root / "race.json").write_text(json.dumps({"meta": {"plan": "free"}, "data": {"race_id": "rc_OTHER", "date": "2026-11-29", "course": "Carlisle", "off_time": "12:30"}}))
            with self.assertRaisesRegex(ValueError, "Race identity mismatch"):
                import_results(root, root / "out.csv")


if __name__ == "__main__":
    unittest.main()
