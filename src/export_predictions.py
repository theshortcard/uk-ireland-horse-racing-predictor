"""Export runner-level experimental probabilities for later calibration."""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

from .io_utils import read_racecard
from .model import predict_race

RACE_FIELDS = ("date", "course", "off_time", "country", "race_id")


def has_rating(row: dict[str, str]) -> bool:
    try:
        value = float(row.get("official_rating", ""))
        return math.isfinite(value) and value >= 0
    except (TypeError, ValueError):
        return False


def export_predictions(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    groups: dict[tuple[str, ...], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[tuple((row.get(field) or "").strip().casefold() for field in RACE_FIELDS)].append(row)

    output: list[dict[str, object]] = []
    for key, runners in sorted(groups.items()):
        coverage = sum(has_rating(row) for row in runners) / len(runners) if runners else 0.0
        if len(runners) < 2 or coverage < 0.70:
            reason = (
                "Fewer than two declared runners"
                if len(runners) < 2
                else "Official-rating coverage below 70%"
            )
            for row in runners:
                output.append({
                    **row, "official_rating_coverage_pct": round(coverage * 100, 2),
                    "rank": "", "model_score": "", "model_win_probability": "",
                    "model_fair_odds": "", "prediction_status": "WITHHELD",
                    "withheld_reason": reason,
                })
            continue

        predictions = predict_race(runners)
        for rank, item in enumerate(predictions, start=1):
            output.append({
                **item,
                "official_rating_coverage_pct": round(coverage * 100, 2),
                "rank": rank,
                "model_score": item.get("model_score", ""),
                "model_win_probability": item.get("win_probability", ""),
                "model_fair_odds": item.get("fair_odds", ""),
                "prediction_status": "PUBLISHED",
                "withheld_reason": "",
            })
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Export all runner-level experimental probabilities.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    rows = read_racecard(args.input)
    exported = export_predictions(rows)
    fields = list(dict.fromkeys(
        field for row in exported for field in row.keys()
    )) if exported else [
        "official_rating_coverage_pct", "rank", "model_score",
        "model_win_probability", "model_fair_odds", "prediction_status",
        "withheld_reason",
    ]
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(exported)
    published = sum(row["prediction_status"] == "PUBLISHED" for row in exported)
    withheld = len(exported) - published
    print(f"Exported {len(exported)} runner rows: {published} published, {withheld} withheld.")
    print("Probabilities are experimental and uncalibrated; no betting edge or EV is asserted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
