"""Convert APIHorseRacing raw result snapshots into a conservative staging CSV.

All provider result and unplaced records are retained. Results are marked
UNVERIFIED, prices are never inferred, and pre-race fields absent on the free
plan remain blank. This is a staging artifact, not approved training data.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

OUTPUT_FIELDS = [
    "race_id", "date", "course", "country", "off_time", "horse",
    "source_horse_id", "cloth", "jockey", "trainer", "horse_age",
    "official_rating", "days_since_run", "odds_decimal", "odds_source",
    "odds_captured_at", "source_name", "retrieved_at", "finish_position",
    "runner_status", "result_status", "result_source", "result_verified_at",
    "source_sp", "source_finish_code", "source_run_status", "source_casualty",
    "source_archive_file",
]
SOURCE_NAME = "APIHorseRacing.com free results API"
STATUS_CODES = {
    "fell": "F", "fallen": "F", "fall": "F",
    "pulled up": "PU", "unseated rider": "UR", "unseated": "UR",
    "brought down": "BD", "ran out": "RO", "refused": "REF",
    "slipped up": "SU", "lost rider": "LR", "disqualified": "DSQ",
    "carried out": "CO", "lame": "L", "non runner": "NR",
    "withdrawn": "WD",
}


def _clean(value: object) -> str:
    return "" if value is None else str(value).strip()


def _normalise_status(value: object) -> str:
    text = _clean(value)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return re.sub(r"[ _-]+", " ", text).strip().casefold()


def _finish_code(runner: dict) -> str:
    status = _normalise_status(runner.get("run_status"))
    casualty = _normalise_status(runner.get("casualty"))
    if status in {"non runner", "withdrawn", "scratched"}:
        return "NR" if status == "non runner" else "WD"
    if casualty:
        return STATUS_CODES.get(casualty, f"API:{_clean(runner.get('casualty'))}")
    if status in STATUS_CODES:
        return STATUS_CODES[status]
    return ""


def _convert_runner(runner: dict, race: dict, region: str, retrieved_at: str, source_file: str) -> dict[str, str]:
    position = _clean(runner.get("position"))
    if position and not re.fullmatch(r"\d+", position):
        position = ""
    run_status = _clean(runner.get("run_status"))
    non_runner = _normalise_status(run_status) in {"non runner", "withdrawn", "scratched"}
    finish_code = _finish_code(runner) if not position else ""
    return {
        "race_id": _clean(race.get("race_id")),
        "date": _clean(race.get("date")),
        "course": _clean(race.get("course")),
        "country": region,
        "off_time": _clean(race.get("off_time")),
        "horse": _clean(runner.get("horse")),
        "source_horse_id": _clean(runner.get("horse_id")),
        "cloth": _clean(runner.get("cloth")),
        "jockey": _clean(runner.get("jockey")),
        "trainer": _clean(runner.get("trainer")),
        "horse_age": "",
        "official_rating": "",
        "days_since_run": "",
        "odds_decimal": "",
        "odds_source": "",
        "odds_captured_at": "",
        "source_name": SOURCE_NAME,
        "retrieved_at": retrieved_at,
        "finish_position": position,
        "runner_status": "NON_RUNNER" if non_runner else "RUNNER",
        "result_status": "UNVERIFIED",
        "result_source": SOURCE_NAME,
        "result_verified_at": "",
        # The free plan withholds SP; preserve only a value if provider ever supplies it.
        "source_sp": _clean(runner.get("sp")),
        "source_finish_code": finish_code,
        "source_run_status": run_status,
        "source_casualty": _clean(runner.get("casualty")),
        "source_archive_file": source_file,
    }


def import_results(input_dir: Path, output_path: Path) -> Counter:
    manifest_path = input_dir / "race_results_manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Missing manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("results")
    if not isinstance(items, list):
        raise ValueError("Manifest results must be a list")

    counts: Counter = Counter()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        seen_races: set[str] = set()
        for item in items:
            if not isinstance(item, dict) or item.get("region") not in {"GB", "IRE"}:
                raise ValueError("Manifest contains an invalid or non-GB/IRE race entry")
            race_id = _clean(item.get("race_id"))
            if not race_id or race_id in seen_races:
                raise ValueError(f"Missing or duplicate race ID in manifest: {race_id!r}")
            seen_races.add(race_id)
            source_file = _clean(item.get("file"))
            if not source_file or Path(source_file).name != source_file:
                raise ValueError(f"Invalid result filename for race {race_id}")
            raw_path = input_dir / source_file
            if not raw_path.is_file():
                raise ValueError(f"Missing raw result file: {source_file}")
            payload = json.loads(raw_path.read_text(encoding="utf-8"))
            if payload.get("meta", {}).get("plan") != "free":
                raise ValueError(f"Unexpected API plan in {source_file}")
            race = payload.get("data")
            if not isinstance(race, dict) or _clean(race.get("race_id")) != race_id:
                raise ValueError(f"Race identity mismatch in {source_file}")
            for field in ("date", "course", "off_time"):
                if not _clean(race.get(field)):
                    raise ValueError(f"Missing {field} in {source_file}")
            if _clean(race.get("course")) != _clean(item.get("course")):
                raise ValueError(f"Course mismatch in {source_file}")
            retrieved_at = _clean(manifest.get("retrieved_at"))
            runner_count = 0
            for group in ("result", "unplaced"):
                runners = race.get(group) or []
                if not isinstance(runners, list):
                    raise ValueError(f"{group} must be a list in {source_file}")
                for runner in runners:
                    if not isinstance(runner, dict):
                        raise ValueError(f"Invalid runner entry in {source_file}")
                    writer.writerow(_convert_runner(runner, race, item["region"], retrieved_at, source_file))
                    runner_count += 1
                    counts[f"records_from_{group}"] += 1
                    if not _clean(runner.get("position")) and _finish_code(runner):
                        counts["non_finisher_or_non_runner_codes"] += 1
                    if not _clean(runner.get("horse_age")):
                        counts["missing_horse_age"] += 1
                    if not _clean(runner.get("official_rating")):
                        counts["missing_official_rating"] += 1
                    if not _clean(runner.get("sp")):
                        counts["source_sp_unavailable"] += 1
            counts["races_imported"] += 1
            counts["runner_records"] += runner_count
            counts[f"races|{item['region']}"] += 1
    counts["total_api_requests"] = int(manifest.get("total_requests", 0))
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage raw APIHorseRacing GB/IRE results without inventing prices or ratings.")
    parser.add_argument("--input-dir", default="data/external/apihorseracing")
    parser.add_argument("--output", default="data/staging/apihorseracing_results.csv")
    args = parser.parse_args()
    try:
        counts = import_results(Path(args.input_dir), Path(args.output))
    except (OSError, json.JSONDecodeError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    print("Import complete. Rows are UNVERIFIED staging records, not approved training/backtest data.")
    for key, value in sorted(counts.items()):
        if not key.startswith("races|"):
            print(f"{key}: {value:,}")
    print(f"UK races: {counts.get('races|GB', 0):,}; Irish races: {counts.get('races|IRE', 0):,}")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
