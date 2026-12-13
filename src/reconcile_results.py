"""Strictly reconcile pre-race predictions with later result records.

Cross-provider race IDs are not assumed to be interchangeable. A race is
matched only on date, country, normalized course and exact off time; a runner
is matched only on normalized horse name within that race. Output remains
UNVERIFIED and is never promoted to training/backtest data automatically.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

RACE_FIELDS = ("date", "country", "course", "off_time")
RESULT_FIELDS = ("finish_position", "source_finish_code", "runner_status", "result_status", "result_source", "result_verified_at")
OUTPUT_STATUS = "UNVERIFIED"


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _normalise_course(value: object) -> str:
    raw = _text(value).replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    text = text.casefold().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "", text)


def _normalise_horse(value: object) -> str:
    raw = _text(value).replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def _race_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    return (
        _text(row.get("date")),
        _text(row.get("country")).upper(),
        _normalise_course(row.get("course")),
        _text(row.get("off_time")),
    )


def reconcile(
    predictions: list[dict[str, str]], results: list[dict[str, str]]
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Attach only unambiguous exact-key results; never alter prediction fields."""
    counts: Counter = Counter({"matched": 0})
    result_races: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in results:
        result_races[_race_key(row)].append(row)

    # A repeated result runner within a race makes that horse key ambiguous.
    indexed: dict[tuple[str, str, str, str], dict[str, list[dict[str, str]]]] = {}
    for key, race_rows in result_races.items():
        by_horse: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in race_rows:
            horse = _normalise_horse(row.get("horse"))
            if horse:
                by_horse[horse].append(row)
        indexed[key] = by_horse

    output: list[dict[str, str]] = []
    seen_prediction_keys: set[tuple[tuple[str, str, str, str], str]] = set()
    for prediction in predictions:
        row = dict(prediction)
        race_key = _race_key(prediction)
        horse_key = _normalise_horse(prediction.get("horse"))
        runner_key = (race_key, horse_key)
        if not all(race_key) or not horse_key:
            status = "INVALID_IDENTITY"
            result_row = None
        elif runner_key in seen_prediction_keys:
            status = "AMBIGUOUS_PREDICTION"
            result_row = None
        else:
            seen_prediction_keys.add(runner_key)
            candidates = indexed.get(race_key, {}).get(horse_key, [])
            if len(candidates) == 1:
                status = "MATCHED"
                result_row = candidates[0]
            elif len(candidates) > 1:
                status = "AMBIGUOUS_RESULT"
                result_row = None
            else:
                status = "NO_MATCH"
                result_row = None

        row["reconciliation_status"] = status
        row["reconciled_result_status"] = OUTPUT_STATUS
        for field in RESULT_FIELDS:
            row[f"result_{field}"] = _text(result_row.get(field)) if result_row else ""
        if result_row:
            counts["matched"] += 1
        else:
            counts[status.casefold()] += 1
        output.append(row)

    counts["prediction_rows"] = len(predictions)
    counts["result_rows"] = len(results)
    counts["result_races"] = len(result_races)
    counts["unmatched_result_rows"] = max(0, len(results) - counts["matched"])
    return output, dict(counts)


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        required = set(RACE_FIELDS) | {"horse"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path} missing columns: {', '.join(sorted(missing))}")
        return [dict(row) for row in reader]


def reconcile_files(prediction_path: str | Path, result_path: str | Path, output_path: str | Path, audit_path: str | Path) -> dict[str, int]:
    predictions = _read_csv(prediction_path)
    results = _read_csv(result_path)
    rows, audit = reconcile(predictions, results)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(field for row in rows for field in row))
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    audit_destination = Path(audit_path)
    audit_destination.parent.mkdir(parents=True, exist_ok=True)
    audit_destination.write_text(json.dumps({
        **audit,
        "matching_rule": "exact date + country + normalized course + exact off_time + normalized horse",
        "cross_provider_race_ids_used": False,
        "result_status": OUTPUT_STATUS,
        "warning": "Diagnostic join only. Provider results are not independently verified; do not use as approved backtest data.",
    }, indent=2) + "\n", encoding="utf-8")
    return audit


def main() -> int:
    parser = argparse.ArgumentParser(description="Strictly reconcile prediction and result CSV files.")
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--results", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--audit", required=True)
    args = parser.parse_args()
    try:
        audit = reconcile_files(args.predictions, args.results, args.output, args.audit)
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(audit, indent=2))
    print("Result joins are UNVERIFIED and are not approved backtest data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
