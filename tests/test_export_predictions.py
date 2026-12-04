"""Tests for runner-level prediction exports."""
import unittest

from src.export_predictions import export_predictions


class ExportPredictionsTests(unittest.TestCase):
    def row(self, horse, rating="100", race="r1"):
        return {
            "race_id": race, "date": "2026-12-04", "course": "Exeter",
            "country": "GB", "off_time": "13:20", "horse": horse,
            "horse_age": "6", "official_rating": rating,
            "days_since_run": "21", "odds_decimal": "",
        }

    def test_exports_every_runner_and_probabilities_sum_to_one(self):
        rows = [self.row("A"), self.row("B", "90"), self.row("C", "80")]
        result = export_predictions(rows)
        self.assertEqual(len(result), 3)
        self.assertTrue(all(r["prediction_status"] == "PUBLISHED" for r in result))
        self.assertAlmostEqual(sum(float(r["model_win_probability"]) for r in result), 1.0, places=5)
        self.assertEqual({r["rank"] for r in result}, {1, 2, 3})

    def test_low_rating_coverage_is_withheld_for_every_runner(self):
        rows = [self.row("A", ""), self.row("B", ""), self.row("C", "100")]
        result = export_predictions(rows)
        self.assertTrue(all(r["prediction_status"] == "WITHHELD" for r in result))
        self.assertTrue(all(r["model_win_probability"] == "" for r in result))
        self.assertTrue(all(r["withheld_reason"] for r in result))

    def test_races_are_processed_separately(self):
        rows = [self.row("A", race="r1"), self.row("B", "90", race="r1"),
                self.row("C", "100", race="r2")]
        result = export_predictions(rows)
        self.assertEqual(len(result), 3)
        self.assertEqual(sum(r["prediction_status"] == "PUBLISHED" for r in result), 2)
        self.assertEqual(sum(r["prediction_status"] == "WITHHELD" for r in result), 1)


if __name__ == "__main__":
    unittest.main()
