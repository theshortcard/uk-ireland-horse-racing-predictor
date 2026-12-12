"""Convert one permitted The Racing API free snapshot into predictor CSV rows.

This adapter is deliberately conservative: it includes only declared races,
excludes explicit NR/N/R and reserve-number entries, and never invents odds.
Keep raw snapshots only as permitted by the provider's terms.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

SOURCE_NAME = "The Racing API free racecards"
RACE_TIMEZONE = ZoneInfo("Europe/London")
MISSING_MARKERS = {"-", "--", "—", "N/A", "NA", "NULL", "NONE"}
OUTPUT_COLUMNS = [
    "race_id", "date", "course", "country", "off_time", "race_type", "rating_band", "horse",
    "horse_age", "official_rating", "days_since_run", "odds_decimal",
    "odds_source", "odds_captured_at", "source_name", "retrieved_at",
    # Preserved racecard features for audit and future validation; not model inputs yet.
    "form", "trainer", "jockey", "weight_lbs", "draw", "headgear",
    "race_name", "race_class", "distance_f", "going", "surface",
    "age_band", "pattern", "prize", "sex_restriction",
]


def _clean_provider_value(value: Any) -> str:
    """Turn provider missing-value markers into an actual blank, never a guess."""
    cleaned = "" if value is None else str(value).strip()
    return "" if cleaned.upper() in MISSING_MARKERS else cleaned


def _has_usable_official_rating(value: str) -> bool:
    """Match the model's definition: finite, numeric and non-negative."""
    try:
        number = float(value)
        return math.isfinite(number) and number >= 0
    except (TypeError, ValueError):
        return False


def _rating_like_fields(runner: dict[str, Any]) -> dict[str, str]:
    """Expose possible alternative rating fields for audit only, never as model inputs."""
    markers = ("rating", "ofr", "rpr", "topspeed", "top_speed", "speed")
    candidates: dict[str, str] = {}
    for key, value in runner.items():
        normalized = str(key).casefold().replace("-", "_").replace(" ", "_")
        if normalized == "ts" or any(marker in normalized for marker in markers):
            cleaned = _clean_provider_value(value)
            if cleaned:
                candidates[str(key)] = cleaned
    return candidates


def _classify_missing_rating(race: dict[str, Any], runner: dict[str, Any]) -> str:
    """Classify a missing OR for audit only; never estimate or fill a rating."""
    race_name = _clean_provider_value(race.get("race_name")).casefold()
    expected_terms = (
        "novice", "maiden", "juvenile", "national hunt flat", "nh flat", "bumper"
    )
    if any(term in race_name for term in expected_terms):
        return "likely_expected_race_conditions"

    last_run = _clean_provider_value(runner.get("last_run"))
    form = _clean_provider_value(runner.get("form"))
    if not last_run and not form:
        return "possible_debutant_no_form_data"
    return "needs_review_unrated_outside_recognised_conditions"


def _local_off_time(race: dict[str, Any]) -> str:
    raw = str(race.get("off_dt", "")).strip()
    if not raw:
        raise ValueError("race is missing off_dt; refusing ambiguous off_time conversion")
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("race off_dt must include a timezone offset")
    return parsed.astimezone(RACE_TIMEZONE).strftime("%H:%M")


def convert_payload(
    payload: dict[str, Any], metadata: dict[str, Any]
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Return normalized active-runner CSV rows and import counts."""
    races = payload.get("racecards")
    if not isinstance(races, list):
        raise ValueError("Snapshot must contain a 'racecards' list.")

    retrieved_at = str(metadata.get("retrieved_at", "")).strip()
    if not retrieved_at:
        raise ValueError("Metadata must contain retrieved_at.")
    captured = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    if captured.tzinfo is None or captured.utcoffset() is None:
        raise ValueError("Metadata retrieved_at must include a timezone offset")

    rows: list[dict[str, str]] = []
    counts = {
        "races_seen": len(races),
        "races_skipped_not_declared": 0,
        "races_skipped_unknown_region": 0,
        "races_included": 0,
        "runner_objects_seen": 0,
        "non_runners_excluded": 0,
        "reserves_excluded": 0,
        "runners_included": 0,
        "missing_official_ratings": 0,
        "missing_days_since_run": 0,
        "rating_coverage_by_race": [],
        "rating_coverage_by_region_and_race_type": {},
        "missing_rating_classification": {
            "likely_expected_race_conditions": 0,
            "possible_debutant_no_form_data": 0,
            "needs_review_unrated_outside_recognised_conditions": 0,
        },
        "missing_rating_review_rows": [],
        "feature_completeness": {},
    }
    grouped_rating_counts: dict[tuple[str, str, str], dict[str, int]] = {}

    for race in races:
        if str(race.get("race_status", "")).strip().lower() != "declared":
            counts["races_skipped_not_declared"] += 1
            continue

        region = str(race.get("region", "")).strip().upper()
        if region not in {"GB", "IRE"}:
            counts["races_skipped_unknown_region"] += 1
            continue

        off_time = _local_off_time(race)
        counts["races_included"] += 1
        runners = race.get("runners")
        if not isinstance(runners, list):
            runners = []

        race_runners_seen = 0
        race_runners_rated = 0
        for runner in runners:
            counts["runner_objects_seen"] += 1
            if not isinstance(runner, dict):
                continue
            number = str(runner.get("number", "")).strip().upper()
            if number in {"NR", "N/R"}:
                counts["non_runners_excluded"] += 1
                continue
            if number.startswith("R"):
                counts["reserves_excluded"] += 1
                continue

            horse = _clean_provider_value(runner.get("horse"))
            if not horse:
                continue

            last_run = _clean_provider_value(runner.get("last_run"))
            age = _clean_provider_value(runner.get("age"))
            rating = _clean_provider_value(runner.get("ofr"))
            if not _has_usable_official_rating(rating):
                rating = ""
                counts["missing_official_ratings"] += 1
                classification = _classify_missing_rating(race, runner)
                counts["missing_rating_classification"][classification] += 1
                counts["missing_rating_review_rows"].append({
                    "race_id": _clean_provider_value(race.get("race_id")),
                    "date": _clean_provider_value(race.get("date")),
                    "course": _clean_provider_value(race.get("course")),
                    "race_name": _clean_provider_value(race.get("race_name")),
                    "horse": horse,
                    "classification": classification,
                    "last_run_present": bool(last_run),
                    "form_present": bool(_clean_provider_value(runner.get("form"))),
                    "rating_like_fields": _rating_like_fields(runner),
                })
            else:
                race_runners_rated += 1
            race_runners_seen += 1
            if not last_run:
                counts["missing_days_since_run"] += 1
            rows.append({
                "race_id": _clean_provider_value(race.get("race_id")),
                "date": _clean_provider_value(race.get("date")),
                "course": _clean_provider_value(race.get("course")),
                "country": region,
                "off_time": off_time,
                "race_type": _clean_provider_value(race.get("type")),
                "rating_band": _clean_provider_value(race.get("rating_band")),
                "horse": horse,
                "horse_age": age,
                "official_rating": rating,
                "days_since_run": last_run,
                "odds_decimal": "",
                "odds_source": "",
                "odds_captured_at": "",
                "source_name": SOURCE_NAME,
                "retrieved_at": retrieved_at,
                "form": _clean_provider_value(runner.get("form")),
                "trainer": _clean_provider_value(runner.get("trainer")),
                "jockey": _clean_provider_value(runner.get("jockey")),
                "weight_lbs": _clean_provider_value(runner.get("lbs")),
                "draw": _clean_provider_value(runner.get("draw")),
                "headgear": _clean_provider_value(runner.get("headgear")),
                "race_name": _clean_provider_value(race.get("race_name")),
                "race_class": _clean_provider_value(race.get("race_class")),
                "distance_f": _clean_provider_value(race.get("distance_f")),
                "going": _clean_provider_value(race.get("going")),
                "surface": _clean_provider_value(race.get("surface")),
                "age_band": _clean_provider_value(race.get("age_band")),
                "pattern": _clean_provider_value(race.get("pattern")),
                "prize": _clean_provider_value(race.get("prize")),
                "sex_restriction": _clean_provider_value(race.get("sex_restriction")),
            })
            counts["runners_included"] += 1

        race_missing = race_runners_seen - race_runners_rated
        race_coverage = (race_runners_rated / race_runners_seen * 100) if race_runners_seen else 0.0
        race_type = _clean_provider_value(race.get("type")) or "UNKNOWN"
        rating_band = _clean_provider_value(race.get("rating_band")) or "UNBANDED"
        race_summary = {
            "race_id": _clean_provider_value(race.get("race_id")),
            "date": _clean_provider_value(race.get("date")),
            "course": _clean_provider_value(race.get("course")),
            "off_time": off_time,
            "region": region,
            "race_type": race_type,
            "rating_band": rating_band,
            "runners_included": race_runners_seen,
            "rated_runners": race_runners_rated,
            "missing_ratings": race_missing,
            "rating_coverage_pct": round(race_coverage, 2),
        }
        counts["rating_coverage_by_race"].append(race_summary)
        group_key = (region, race_type, rating_band)
        group = grouped_rating_counts.setdefault(group_key, {"runners": 0, "rated": 0})
        group["runners"] += race_runners_seen
        group["rated"] += race_runners_rated

    feature_fields = [
        "form", "trainer", "jockey", "weight_lbs", "draw", "headgear",
        "race_name", "race_class", "distance_f", "going", "surface",
        "age_band", "pattern", "prize", "sex_restriction",
    ]
    counts["feature_completeness"] = {
        field: {
            "populated": sum(bool((row.get(field) or "").strip()) for row in rows),
            "missing": sum(not bool((row.get(field) or "").strip()) for row in rows),
            "coverage_pct": round(
                sum(bool((row.get(field) or "").strip()) for row in rows) / len(rows) * 100, 1
            ) if rows else 0.0,
        }
        for field in feature_fields
    }
    counts["rating_coverage_by_region_and_race_type"] = {
        " | ".join(key): {
            "runners": value["runners"],
            "rated_runners": value["rated"],
            "missing_ratings": value["runners"] - value["rated"],
            "rating_coverage_pct": round(value["rated"] / value["runners"] * 100, 2) if value["runners"] else 0.0,
        }
        for key, value in sorted(grouped_rating_counts.items())
    }
    return rows, counts


def write_csv(rows: list[dict[str, str]], output_path: str | Path) -> None:
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def write_feature_completeness_report(counts: dict[str, Any], output_path: str | Path) -> None:
    """Report preserved raw feature availability without treating fields as model signals."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    feature_counts = counts.get("feature_completeness", {})
    lines = [
        "# Racecard feature completeness audit",
        "",
        "> These fields are preserved for research and validation only. They are not used by the prediction model.",
        "",
        f"- Active runners: {counts.get('runners_included', 0)}",
        "",
        "| Field | Populated | Missing | Coverage |",
        "|---|---:|---:|---:|",
    ]
    for field, values in feature_counts.items():
        lines.append(
            f"| {field} | {values.get('populated', 0)} | {values.get('missing', 0)} | "
            f"{values.get('coverage_pct', 0):.1f}% |"
        )
    lines.extend([
        "",
        "## Next validation stage",
        "",
        "- Do not add these fields to model scoring until their definitions, timing and historical availability are verified.",
        "- Form strings need a documented parser and must be limited to runs before the target race.",
        "- Trainer and jockey features require date-safe historical aggregates; current names alone are not performance statistics.",
        "- Weight, draw, going, distance, class and surface require discipline-specific handling and out-of-sample testing.",
        "- Empty source values remain blank; no feature values are inferred.",
        "",
    ])
    destination.write_text("\\n".join(lines), encoding="utf-8")


def write_missing_rating_report(counts: dict[str, Any], output_path: str | Path) -> None:
    """Write a human-readable audit of missing ratings; never estimate ratings."""
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    classifications = counts.get("missing_rating_classification", {})
    labels = {
        "likely_expected_race_conditions": "Likely expected from race conditions",
        "possible_debutant_no_form_data": "Possible debutant / no form data",
        "needs_review_unrated_outside_recognised_conditions": "Needs review: unrated outside recognised conditions",
    }
    lines = [
        "# Missing official ratings audit",
        "",
        "> Audit classifications are heuristic review flags only. They do not confirm why a rating is absent.",
        "> Official ratings remain blank; no ratings are estimated or filled.",
        "",
        f"- Active runners: {counts.get('runners_included', 0)}",
        f"- Runners with missing official ratings: {counts.get('missing_official_ratings', 0)}",
        "",
        "## Summary",
        "",
        "| Classification | Runners |",
        "|---|---:|",
    ]
    for key, label in labels.items():
        lines.append(f"| {label} | {int(classifications.get(key, 0))} |")

    rows = counts.get("missing_rating_review_rows", [])
    lines.extend(["", "## Runner-level details", ""])
    if not rows:
        lines.append("No missing official ratings were found in this snapshot.")
    else:
        lines.extend([
            "| Date | Course | Off time | Race | Horse | Classification | Last run data | Form data |",
            "|---|---|---:|---|---|---|---|---|",
        ])
        race_times = {
            (race.get("race_id", ""), race.get("date", ""), race.get("course", "")): race.get("off_time", "")
            for race in counts.get("rating_coverage_by_race", [])
        }
        for row in rows:
            key = (row.get("race_id", ""), row.get("date", ""), row.get("course", ""))
            values = [
                row.get("date", ""), row.get("course", ""), race_times.get(key, ""),
                row.get("race_name", ""), row.get("horse", ""),
                labels.get(row.get("classification", ""), row.get("classification", "")),
                "Yes" if row.get("last_run_present") else "No",
                "Yes" if row.get("form_present") else "No",
            ]
            escaped = [str(value).replace("|", "\\|").replace("\\n", " ") for value in values]
            lines.append("| " + " | ".join(escaped) + " |")
    candidate_counts: dict[str, int] = {}
    candidate_examples: dict[str, list[str]] = {}
    for row in rows:
        for field, value in row.get("rating_like_fields", {}).items():
            candidate_counts[field] = candidate_counts.get(field, 0) + 1
            examples = candidate_examples.setdefault(field, [])
            if value not in examples and len(examples) < 5:
                examples.append(value)
    lines.extend(["", "## Other rating-like fields in the feed", ""])
    lines.append("> These are provider fields found on runners with a missing official rating. They are diagnostic candidates only; they are not mapped to official ratings or used by the model.")
    if not candidate_counts:
        lines.append("")
        lines.append("No populated rating-like alternative fields were found on the unrated runners in this snapshot.")
    else:
        lines.extend(["", "| Provider field | Unrated runners with value | Example values |", "|---|---:|---|"])
        for field in sorted(candidate_counts):
            examples = ", ".join(candidate_examples[field])
            safe_field = str(field).replace("|", "\\|")
            safe_examples = examples.replace("|", "\\|").replace("\\n", " ")
            lines.append(f"| {safe_field} | {candidate_counts[field]} | {safe_examples} |")
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- “Likely expected” is based only on recognised novice, maiden, juvenile or National Hunt Flat/bumper wording in the race name.",
        "- “Possible debutant” means both last-run and form fields were absent in the feed; it is not proof the horse has never raced.",
        "- “Needs review” means the feed supplied some previous-run/form evidence but no usable official rating, outside the recognised race-name terms.",
        "- Check provider data and race conditions before drawing conclusions. Do not substitute inferred ratings.",
        "",
    ])
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert one raw Racing API free racecard snapshot to predictor CSV."
    )
    parser.add_argument("--snapshot", required=True, help="Raw racecards JSON snapshot")
    parser.add_argument("--metadata", required=True, help="Matching credential-free metadata JSON")
    parser.add_argument("--output", required=True, help="Output CSV path")
    parser.add_argument("--missing-ratings-report", help="Optional Markdown audit report path")
    parser.add_argument("--feature-audit-report", help="Optional Markdown audit report path for preserved feature coverage")
    args = parser.parse_args()

    payload = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
    metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))
    rows, counts = convert_payload(payload, metadata)
    write_csv(rows, args.output)
    if args.missing_ratings_report:
        write_missing_rating_report(counts, args.missing_ratings_report)
        print(f"Wrote missing-ratings audit to {args.missing_ratings_report}")
    if args.feature_audit_report:
        write_feature_completeness_report(counts, args.feature_audit_report)
        print(f"Wrote feature-completeness audit to {args.feature_audit_report}")

    print(json.dumps(counts, indent=2))
    print(f"Wrote {len(rows)} active runner rows to {args.output}")
    print("Odds were left blank; no market edge or EV can be calculated.")
    print("Only declared races were included; NR/N/R and reserve entries were excluded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
