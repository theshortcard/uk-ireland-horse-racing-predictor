"""A deliberately simple, explainable baseline win-probability model."""
from __future__ import annotations

import math


def _number(value: str | float | int | None, default: float = 0.0) -> float:
    try:
        number = float(value) if value not in (None, "") else default
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def _has_rating(value: str | float | int | None) -> bool:
    """Return whether an actual numeric official rating was supplied."""
    if value is None or str(value).strip().upper() in {"", "-", "--", "—", "N/A", "NA", "NULL", "NONE"}:
        return False
    try:
        number = float(value)
        return math.isfinite(number) and number >= 0
    except (TypeError, ValueError):
        return False


def _has_days_since_run(value: str | float | int | None) -> bool:
    """Return whether a usable non-negative days-since-run value was supplied."""
    if value is None or str(value).strip().upper() in {"", "-", "--", "—", "N/A", "NA", "NULL", "NONE"}:
        return False
    try:
        number = float(value)
        return math.isfinite(number) and number >= 0
    except (TypeError, ValueError):
        return False


def score_runner(row: dict[str, str]) -> float:
    """Create a positive relative score from public racecard-style fields.

    Official rating is the main signal. Missing ratings receive an explicit,
    neutral fallback of 80; callers/reporting must preserve the missing flag.
    Recency adjustments apply only when a usable last-run value was supplied.
    """
    rating = _number(row.get("official_rating"), 80.0)
    has_days = _has_days_since_run(row.get("days_since_run"))
    days = _number(row.get("days_since_run"), 0.0)
    age = _number(row.get("horse_age"), 5.0)

    score = math.exp(max(-20.0, min(20.0, (rating - 80.0) / 35.0)))
    if has_days and days > 120:
        score *= 0.90
    elif has_days and 7 <= days <= 45:
        score *= 1.03
    if age < 3 or age > 12:
        score *= 0.97
    return max(score, 1e-9)


def predict_race(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    """Return normalized experimental probabilities and market comparisons."""
    if not rows:
        return []
    scores = [score_runner(row) for row in rows]
    total = sum(scores)
    raw_implied: list[float | None] = []
    for row in rows:
        odds = _number(row.get("odds_decimal"), 0.0)
        raw_implied.append(1.0 / odds if odds > 1.0 else None)

    complete_market = all(value is not None for value in raw_implied)
    overround = sum(value for value in raw_implied if value is not None) if complete_market else None

    output: list[dict[str, object]] = []
    for row, score, implied in zip(rows, scores, raw_implied):
        probability = score / total
        odds = _number(row.get("odds_decimal"), 0.0)
        ev = probability * odds - 1.0 if odds > 1.0 else None
        market_probability = implied / overround if complete_market and overround else None
        rating_missing = not _has_rating(row.get("official_rating"))
        days_missing = not _has_days_since_run(row.get("days_since_run"))
        output.append({
            **row,
            "official_rating_missing": rating_missing,
            "rating_treatment": "Missing — neutral fallback of 80" if rating_missing else "Supplied",
            "days_since_run_missing": days_missing,
            "recency_treatment": "No adjustment — days since run missing" if days_missing else "Supplied days used",
            "model_score": round(score, 6),
            "win_probability": round(probability, 6),
            "implied_probability": round(implied, 6) if implied is not None else None,
            "market_probability": round(market_probability, 6) if market_probability is not None else None,
            "probability_edge": round(probability - market_probability, 6) if market_probability is not None else None,
            "market_overround": round(overround, 6) if overround is not None else None,
            "fair_odds": round(1.0 / probability, 2) if probability > 0 else None,
            "expected_value": round(ev, 6) if ev is not None else None,
        })
    return sorted(output, key=lambda item: float(item["win_probability"]), reverse=True)
