""""Strictly reconcile pre-race predictions with later result records.

Race times from different providers may represent scheduled versus actual off
times. A race is therefore matched only when date, country and normalized
course agree and the nearest off-time is unique, mutual and within five minutes.
A runner is then matched only by normalized horse name within that race.
Output remains UNVERIFIED and is never promoted to backtest data automatically.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

RESULT_FIELDS = ("finish_position", "source_finish_code", "runner_status", "result_status", "result_source", "result_verified_at")
OUTPUT_STATUS = "UNVERIFIED"
MAX_OFF_TIME_DIFFERENCE_SECONDS = 5 * 60


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _normalise_course(value: object) -> str:
    raw = _text(value).replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    # Providers sometimes append the all-weather surface as a suffix, while
    # other feeds publish the course name alone. It is not part of the venue.
    raw = re.sub(r"\s*\(\s*AW\s*\)\s*$", "", raw, flags=re.IGNORECASE)
    text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    text = text.casefold().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "", text)


def _normalise_horse(value: object) -> str:
    raw = _text(value).replace("’", "'").replace("‘", "'").replace("ʼ", "'")
    text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


def _time_seconds(value: object) -> int | None:
    raw = _text(value)
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", raw)
    if not match:
        return None
    hour, minute, second = (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))
    if hour > 23 or minute > 59 or second > 59:
        return None
    return hour * 3600 + minute * 60 + second


def _race_base_key(row: dict[str, str]) -> tuple[str, str, str]:
    return (
        _text(row.get("date")),
        _text(row.get("country")).upper(),
        _normalise_course(row.get("course")),
    )


def _race_time_key(row: dict[str, str]) -> tuple[tuple[str, str, str], str]:
    return (_race_base_key(row), _text(row.get("off_time")))


def _build_race_mapping(
    predictions: list[dict[str, str]], results: list[dict[str, str]]
) -> tuple[dict[tuple[tuple[str, str, str], str], tuple[tuple[str, str, str], str]], set]:
    pred_races: dict[tuple[tuple[str, str, str], str], int] = {}
    result_races: dict[tuple[tuple[str, str, str], str], int] = {}
    for row in predictions:
        key = _race_time_key(row)
        pred_races[key] = _time_seconds(key[1]) if _time_seconds(key[1]) is not None else -1
    for row in results:
        key = _race_time_key(row)
        result_races[key] = _time_seconds(key[1]) if _time_seconds(key[1]) is not None else -1

    candidates: dict[tuple[tuple[str, str, str], str], list[tuple[tuple[tuple[str, str, str], str], int]]] = {}
    for pkey, pseconds in pred_races.items():
        if pseconds < 0 or not all(pkey[0]):
            candidates[pkey] = []
            continue
        possible = []
        for rkey, rseconds in result_races.items():
            if rkey[0] != pkey[0] or rseconds < 0:
                continue
            delta = abs(rseconds - pseconds)
            if delta <= MAX_OFF_TIME_DIFFERENCE_SECONDS:
                possible.append((rkey, delta))
        candidates[pkey] = sorted(possible, key=lambda item: item[1])

    # Only accept a unique nearest result time, and require that result time to
    # have this prediction time as its unique nearest prediction time too.
    proposed = {}
    ambiguous = set()
    for pkey, options in candidates.items():
        if not options:
            continue
        # If more than one result race is within the tolerance, do not guess,
        # even when one is a minute closer than another.
        if len(options) > 1:
            ambiguous.add(pkey)
            continue
        proposed[pkey] = options[0][0]

    reverse: dict[tuple[tuple[str, str, str], str], list[tuple[tuple[str, str, str], str]]] = defaultdict(list)
    for pkey, rkey in proposed.items():
        reverse[rkey].append(pkey)

    mapping = {}
    for pkey, rkey in proposed.items():
        competing = reverse[rkey]
        if len(competing) != 1:
            ambiguous.add(pkey)
            continue
        # Confirm this is also the unique nearest prediction race for rkey.
        rseconds = result_races[rkey]
        reverse_options = []
        for other_pkey, pseconds in pred_races.items():
            if other_pkey[0] == rkey[0] and pseconds >= 0:
                delta = abs(rseconds - pseconds)
                if delta <= MAX_OFF_TIME_DIFFERENCE_SECONDS:
                    reverse_options.append((other_pkey, delta))
        reverse_options.sort(key=lambda item: item[1])
        if not reverse_options or reverse_options[0][0] != pkey or len(reverse_options) > 1:
            ambiguous.add(pkey)
            continue
        mapping[pkey] = rkey
    return mapping, ambiguous


def reconcile(
    predictions: list[dict[str, str]], results: list[dict[str, str]]
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Attach only unambiguous exact-runner matches within safely paired races."""
    counts: Counter = Counter({
        "matched": 0,
        "result_only_rows": 0,
        "result_only_non_runners": 0,
        "result_only_runners": 0,
        "result_only_other_status": 0,
    })
    result_races: dict[tuple[tuple[str, str, str], str], list[dict[str, str]]] = defaultdict(list)
    for row in results:
        result_races[_race_time_key(row)].append(row)

    indexed: dict[tuple[tuple[str, str, str], str], dict[str, list[dict[str, str]]]] = {}
    for key, race_rows in result_races.items():
        by_horse: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in race_rows:
            horse = _normalise_horse(row.get("horse"))
            if horse:
                by_horse[horse].append(row)
        indexed[key] = by_horse

    race_mapping, ambiguous_races = _build_race_mapping(predictions, results)
    output: list[dict[str, str]] = []
    matched_result_ids: set[int] = set()
    seen_prediction_keys: set[tuple[tuple[tuple[str, str, str], str], str]] = set()
    for prediction in predictions:
        row = dict(prediction)
        prediction_race_key = _race_time_key(prediction)
        horse_key = _normalise_horse(prediction.get("horse"))
        runner_key = (prediction_race_key, horse_key)
        result_row = None
        if not all(prediction_race_key[0]) or _time_seconds(prediction_race_key[1]) is None or not horse_key:
            status = "INVALID_IDENTITY"
        elif runner_key in seen_prediction_keys:
            status = "AMBIGUOUS_PREDICTION"
        else:
            seen_prediction_keys.add(runner_key)
            result_race_key = race_mapping.get(prediction_race_key)
            if result_race_key is None:
                status = "AMBIGUOUS_RACE_TIME" if prediction_race_key in ambiguous_races else "NO_MATCH"
            else:
                candidates = indexed.get(result_race_key, {}).get(horse_key, [])
                if len(candidates) == 1:
                    status, result_row = "MATCHED", candidates[0]
                elif len(candidates) > 1:
                    status = "AMBIGUOUS_RESULT"
                else:
                    status = "NO_MATCH"

        row["reconciliation_status"] = status
        row["reconciled_result_status"] = OUTPUT_STATUS
        for field in RESULT_FIELDS:
            row[f"result_{field}"] = _text(result_row.get(field)) if result_row else ""
        if result_row:
            counts["matched"] += 1
            matched_result_ids.add(id(result_row))
        else:
            counts[status.casefold()] += 1
        output.append(row)

    counts["prediction_rows"] = len(predictions)
    counts["result_rows"] = len(results)
    counts["result_races"] = len(result_races)
    counts["unmatched_result_rows"] = max(0, len(results) - counts["matched"])
    counts["race_time_matches"] = len(race_mapping)
    counts["ambiguous_race_times"] = len(ambiguous_races)

    # Classify result-feed runners absent from the prediction snapshot. These
    # are diagnostic categories only; provider status remains unverified.
    result_only = [row for row in results if id(row) not in matched_result_ids]
    counts["result_only_rows"] = len(result_only)
    for row in result_only:
        runner_status = _text(row.get("runner_status")).upper()
        source_status = _text(row.get("source_run_status")).casefold()
        finish_code = _text(row.get("source_finish_code")).upper()
        if runner_status == "NON_RUNNER" or source_status in {"non_runner", "non-runner", "nonrunner"} or finish_code == "NR":
            counts["result_only_non_runners"] += 1
        elif runner_status == "RUNNER" or source_status in {"ran", "runner"}:
            counts["result_only_runners"] += 1
        else:
            counts["result_only_other_status"] += 1
    return output, dict(counts)


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        required = {"date", "country", "course", "off_time", "horse"}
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
        "matching_rule": "exact date + country + normalized course + unique mutual nearest off_time within 5 minutes + normalized horse",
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
