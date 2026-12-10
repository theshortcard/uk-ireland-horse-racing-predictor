"""Safe, source-agnostic matching for future official-rating imports.

This module is deliberately NOT wired into the live predictor. It accepts
already-authorized, normalized rating records and enforces conservative
matching and point-in-time availability rules.
"""
from __future__ import annotations

import math
import unicodedata
from datetime import date, datetime


VALID_REGIONS = {"GB", "IRE"}
VALID_RATING_CODES = {"FLAT", "AW", "CHASE", "HURDLE"}


def normalize_horse_name(value: object) -> str:
    """Normalize spacing, case, accents and punctuation for exact-key matching."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return "".join(char for char in text.casefold() if char.isalnum())


def _parse_date(value: object, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)") from exc


def _parse_timestamp(value: object, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO timestamp with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return parsed


def _valid_rating(value: object) -> bool:
    if isinstance(value, bool) or value in (None, ""):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number >= 0


def match_official_rating(
    runner: dict,
    records: list[dict],
    *,
    race_date: str,
    prediction_at: str,
) -> dict:
    """Find one unambiguous rating available at prediction time.

    Required record fields: horse_name, region, rating_code, rating,
    effective_date, retrieved_at, source. No fuzzy matching is performed.
    The latest eligible effective date is selected; tied duplicate records
    are rejected rather than guessed.
    """
    target_name = normalize_horse_name(runner.get("horse_name"))
    region = str(runner.get("region", "")).strip().upper()
    code = str(runner.get("rating_code", "")).strip().upper()
    if not target_name or region not in VALID_REGIONS or code not in VALID_RATING_CODES:
        return {"status": "INVALID_RUNNER_KEY", "record": None}

    target_date = _parse_date(race_date, "race_date")
    cutoff = _parse_timestamp(prediction_at, "prediction_at")

    same_key = [
        row for row in records
        if normalize_horse_name(row.get("horse_name")) == target_name
        and str(row.get("region", "")).strip().upper() == region
        and str(row.get("rating_code", "")).strip().upper() == code
    ]
    if not same_key:
        return {"status": "NO_EXACT_MATCH", "record": None}

    eligible = []
    had_future_effective = False
    had_late_retrieval = False
    for row in same_key:
        effective = _parse_date(row.get("effective_date"), "effective_date")
        retrieved = _parse_timestamp(row.get("retrieved_at"), "retrieved_at")
        if effective > target_date:
            had_future_effective = True
            continue
        if retrieved > cutoff:
            had_late_retrieval = True
            continue
        eligible.append((effective, retrieved, row))

    if not eligible:
        if had_late_retrieval:
            return {"status": "NOT_AVAILABLE_AT_PREDICTION", "record": None}
        if had_future_effective:
            return {"status": "FUTURE_EFFECTIVE_DATE_BLOCKED", "record": None}
        return {"status": "NO_ELIGIBLE_SNAPSHOT", "record": None}

    latest_effective = max(item[0] for item in eligible)
    latest_rows = [item for item in eligible if item[0] == latest_effective]
    latest_retrieval = max(item[1] for item in latest_rows)
    winners = [item[2] for item in latest_rows if item[1] == latest_retrieval]
    if len(winners) != 1:
        return {"status": "AMBIGUOUS_MATCH", "record": None}

    selected = winners[0]
    if not _valid_rating(selected.get("rating")) or not str(selected.get("source", "")).strip():
        return {"status": "INCOMPLETE_SOURCE_RECORD", "record": None}
    return {"status": "MATCHED", "record": dict(selected)}
