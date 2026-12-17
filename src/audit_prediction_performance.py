"""Diagnostic-only summary of reconciled predictions and unverified results.

This report describes coverage and observed finish fields. It deliberately does
not calculate strike rate, calibration, scoring rules, ROI, EV, or profitability.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def _value(row: dict[str, str], *names: str) -> str:
    for name in names:
        value = (row.get(name) or "").strip()
        if value:
            return value
    return ""


def audit_rows(rows: list[dict[str, str]]) -> tuple[dict, list[dict[str, str]]]:
    counts: Counter = Counter()
    finishes: Counter = Counter()
    races: dict[tuple[str, str, str, str], Counter] = defaultdict(Counter)
    published_probability_rows = 0
    matched_published_probability_rows = 0

    for row in rows:
        counts["prediction_rows"] += 1
        status = _value(row, "prediction_status").upper() or "UNSPECIFIED"
        reconciliation = _value(row, "reconciliation_status").upper() or "UNSPECIFIED"
        position = _value(row, "result_finish_position", "finish_position")
        probability = _value(row, "win_probability", "model_win_probability")
        is_published = status == "PUBLISHED" and bool(probability)

        counts[f"prediction_status_{status.lower()}"] += 1
        counts[f"reconciliation_{reconciliation.lower()}"] += 1
        if reconciliation == "MATCHED":
            counts["matched_rows"] += 1
            if position.isdigit():
                finishes[f"position_{int(position)}"] += 1
                counts["matched_rows_with_numeric_finish_position"] += 1
            elif _value(row, "result_source_finish_code", "source_finish_code"):
                finishes["non_numeric_finish_code"] += 1
                counts["matched_rows_with_finish_code"] += 1
            else:
                finishes["blank_finish_outcome"] += 1
                counts["matched_rows_with_blank_finish_outcome"] += 1
        else:
            counts["unmatched_rows"] += 1

        if is_published:
            published_probability_rows += 1
            counts["published_rows_with_probability"] += 1
            if reconciliation == "MATCHED":
                matched_published_probability_rows += 1
                counts["matched_published_rows_with_probability"] += 1

        race_key = (
            _value(row, "date"),
            _value(row, "country").upper(),
            _value(row, "course"),
            _value(row, "off_time"),
        )
        race = races[race_key]
        race["prediction_rows"] += 1
        if reconciliation == "MATCHED":
            race["matched_rows"] += 1
        if is_published:
            race["published_probability_rows"] += 1
            if reconciliation == "MATCHED":
                race["matched_published_probability_rows"] += 1
        if status == "WITHHELD":
            race["withheld_rows"] += 1

    race_rows = []
    for key, values in sorted(races.items()):
        race_rows.append({
            "date": key[0], "country": key[1], "course": key[2], "off_time": key[3],
            **dict(values),
            "all_prediction_rows_matched": values["prediction_rows"] > 0 and values["matched_rows"] == values["prediction_rows"],
        })

    report = {
        "report_status": "UNVERIFIED_DIAGNOSTIC_ONLY",
        "prediction_rows": counts["prediction_rows"],
        "matched_rows": counts["matched_rows"],
        "unmatched_rows": counts["unmatched_rows"],
        "published_rows_with_probability": published_probability_rows,
        "matched_published_rows_with_probability": matched_published_probability_rows,
        "withheld_rows": counts["prediction_status_withheld"],
        "finish_position_counts_among_matched": dict(sorted(finishes.items())),
        "reconciliation_status_counts": {
            key.removeprefix("reconciliation_"): value
            for key, value in sorted(counts.items()) if key.startswith("reconciliation_")
        },
        "prediction_status_counts": {
            key.removeprefix("prediction_status_"): value
            for key, value in sorted(counts.items()) if key.startswith("prediction_status_")
        },
        "matched_rows_with_numeric_finish_position": counts["matched_rows_with_numeric_finish_position"],
        "matched_rows_with_finish_code": counts["matched_rows_with_finish_code"],
        "matched_rows_with_blank_finish_outcome": counts["matched_rows_with_blank_finish_outcome"],
        "race_groups": len(races),
        "races_with_any_match": sum(1 for r in races.values() if r["matched_rows"]),
        "races_with_all_prediction_rows_matched": sum(1 for r in races.values() if r["prediction_rows"] and r["matched_rows"] == r["prediction_rows"]),
        "races_with_published_probability": sum(1 for r in races.values() if r["published_probability_rows"]),
        "prediction_row_reconciliation_complete_races": sum(1 for r in races.values() if r["prediction_rows"] == r["matched_rows"]),
        "metrics_suppressed": ["strike_rate", "accuracy", "brier_score", "log_loss", "calibration", "ROI", "EV", "profitability"],
        "warning": "Provider results are UNVERIFIED and matching may be partial. A race with all prediction rows matched is NOT confirmed to have a complete actual field; unmatched provider result rows remain outside this CSV. This is descriptive coverage only, not a model performance or betting-edge evaluation.",
    }
    return report, race_rows


def audit_file(input_path: Path, json_path: Path, csv_path: Path) -> dict:
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("Input CSV has no header")
        required = {"date", "country", "course", "off_time", "horse", "reconciliation_status"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
        report, race_rows = audit_rows(list(reader))
    json_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    fields = ["date", "country", "course", "off_time", "prediction_rows", "matched_rows",
              "published_probability_rows", "matched_published_probability_rows", "withheld_rows", "all_prediction_rows_matched"]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(race_rows)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a diagnostic-only prediction/results coverage audit.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--json-output", required=True)
    parser.add_argument("--race-csv-output", required=True)
    args = parser.parse_args()
    try:
        report = audit_file(Path(args.input), Path(args.json_output), Path(args.race_csv_output))
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    print("UNVERIFIED_DIAGNOSTIC_ONLY: no performance or betting-edge metrics calculated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
