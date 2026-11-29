"""Human-readable daily prediction report."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from .model import predict_race
from .provenance import audit_provenance


def _race_key(row: dict[str, str]) -> tuple[str, str, str, str, str]:
    """Avoid combining separate races when a source reuses its race ID."""
    return tuple(
        (row.get(field) or "").strip().casefold()
        for field in ("date", "course", "off_time", "country", "race_id")
    )


def _has_official_rating(row: dict[str, str]) -> bool:
    value = (row.get("official_rating") or "").strip()
    if not value:
        return False
    try:
        number = float(value)
        return number >= 0 and number != float("inf") and number == number
    except (TypeError, ValueError):
        return False


def build_report(rows: list[dict[str, str]], issues: list[str]) -> str:
    """Build a report; suppress market edges and EV unless provenance is clean."""
    groups: dict[tuple[str, str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[_race_key(row)].append(row)

    provenance_issues = audit_provenance(rows)
    provenance_ok = not provenance_issues
    all_issues = list(issues) + provenance_issues
    rated_count = sum(_has_official_rating(row) for row in rows)
    missing_rating_count = len(rows) - rated_count
    missing_days_count = sum(
        not (row.get("days_since_run") or "").strip()
        or (row.get("days_since_run") or "").strip().upper() in {"-", "--", "—", "N/A", "NA", "NULL", "NONE"}
        for row in rows
    )
    overall_coverage = (rated_count / len(rows) * 100) if rows else 0.0

    lines = [
        "# UK & Ireland Horse Racing — Daily Model Report",
        "",
        "> Experimental baseline only. Probabilities are not proven forecasts or betting advice.",
        "",
        f"Races processed: {len(groups)}",
        f"Runners processed: {len(rows)}",
        f"Official-rating coverage: {rated_count}/{len(rows)} ({overall_coverage:.1f}%)",
        f"Runners with missing official ratings: {missing_rating_count}",
        f"Runners with missing days-since-run data: {missing_days_count}",
        "",
        "## Data quality",
        "",
    ]
    if all_issues:
        lines.extend([f"- WARNING: {issue}" for issue in all_issues])
    else:
        lines.append("- Structural validation and supplied provenance checks passed.")
    if missing_rating_count:
        lines.append(
            f"- OFFICIAL-RATING LIMITATION: {missing_rating_count} runner(s) have no usable rating. "
            "Their score uses a neutral fallback of 80; this is not a supplied or estimated rating."
        )
    if missing_days_count:
        lines.append(
            f"- RECENCY DATA LIMITATION: {missing_days_count} runner(s) have no usable days-since-run value. "
            "No recent-run bonus or long-absence penalty is applied to those runners."
        )
    if provenance_ok:
        lines.append("- Price provenance gate: PASSED. Market comparisons are shown only where the entire field has valid prices.")
    else:
        lines.append("- PRICE PROVENANCE GATE: BLOCKED. Market fair probabilities, probability edges and raw EV are suppressed.")
    # Separate missing marks in unbanded/non-handicap races from gaps in
    # handicap races. A blank in a non-handicap is not automatically a feed error.
    missing_rating_rows = [row for row in rows if not _has_official_rating(row)]
    if missing_rating_rows:
        unbanded_missing = sum(not (row.get("rating_band") or "").strip() for row in missing_rating_rows)
        banded_missing = len(missing_rating_rows) - unbanded_missing
        lines.extend([
            "",
            "## Official-rating checks",
            "",
            f"{len(missing_rating_rows)} runner(s) have no usable official rating in the free racecard feed: "
            f"{unbanded_missing} in races with no published rating band and {banded_missing} in races with a rating band.",
            "",
            "A blank rating in a race with no rating band is common in non-handicap races and does not by itself prove a feed error or that a BHA handicap mark exists. Check only where useful. "
            "A blank in a race with a rating band is a higher-priority item to verify. Do not treat any blank as zero or use an assumed rating.",
            "",
            "| Date | Course | Off time | Country | Race type | Rating band | Horse | Check |",
            "|---|---|---:|---|---|---|---|---|",
        ])
        for row in sorted(missing_rating_rows, key=lambda item: _race_key(item) + ((item.get("horse") or "").casefold(),)):
            safe_horse = (row.get("horse") or "Unknown").replace("|", "\\\\|")
            safe_course = (row.get("course") or "Unknown").replace("|", "\\\\|")
            race_type = (row.get("race_type") or "Unknown").replace("|", "\\\\|")
            rating_band = (row.get("rating_band") or "None supplied").replace("|", "\\\\|")
            check = "Check feed/source" if rating_band != "None supplied" else "Optional lookup"
            lines.append(
                f"| {row.get('date', '')} | {safe_course} | {row.get('off_time', '')} | "
                f"{row.get('country', '')} | {race_type} | {rating_band} | {safe_horse} | {check} |"
            )

    lines.extend(["", "## Race predictions", ""])

    for race_key, runners in sorted(groups.items()):
        first = runners[0]
        race_id = first.get("race_id", "UNKNOWN")
        race_rated = sum(_has_official_rating(row) for row in runners)
        race_total = len(runners)
        race_coverage = race_rated / race_total * 100 if race_total else 0.0
        coverage_label = "Good" if race_coverage >= 90 else ("Partial" if race_coverage >= 70 else "Low")
        lines.append(f"### {race_id} — {first.get('course', 'Unknown course')} ({first.get('date', 'date unknown')} {first.get('off_time', '')})")
        lines.append("")
        lines.append(
            f"Official-rating coverage: {race_rated}/{race_total} ({race_coverage:.1f}%) — {coverage_label}. "
            "This is a data-completeness label, not a calibrated confidence rating."
        )
        lines.append("")
        if race_coverage < 70:
            lines.append("**INSUFFICIENT DATA — no ranking or win probabilities published.** Official-rating coverage is below the 70% minimum.")
            lines.append("")
            lines.append("| Horse | Official rating | Days since run | Status |")
            lines.append("|---|---:|---:|---|")
            for runner in runners:
                rating = runner.get("official_rating")
                rating_text = str(rating).strip() if _has_official_rating(runner) else "Missing"
                days = (runner.get("days_since_run") or "").strip()
                days_text = days if days and days.upper() not in {"-", "--", "—", "N/A", "NA", "NULL", "NONE"} else "Missing"
                status_parts = []
                status_parts.append("Rating supplied" if _has_official_rating(runner) else "No usable rating")
                if days_text == "Missing":
                    status_parts.append("No recency adjustment")
                lines.append(f"| {runner.get('horse', '')} | {rating_text} | {days_text} | {'; '.join(status_parts)} |")
        else:
            lines.append("| Rank | Horse | Rating data | Days since run | Model win % | Market fair % | Edge (pp) | Model fair odds | Odds | Raw EV % |")
            lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|")
            for rank, item in enumerate(predict_race(runners), start=1):
                odds = item.get("odds_decimal")
                market_probability = item.get("market_probability") if provenance_ok else None
                edge = item.get("probability_edge") if provenance_ok else None
                ev = item.get("expected_value") if provenance_ok and market_probability is not None else None
                fair_odds = item.get("fair_odds")
                odds_text = f"{float(odds):.2f}" if odds not in (None, "") else "Not supplied"
                if odds not in (None, "") and not provenance_ok:
                    odds_text += " (unverified)"
                ev_text = f"{float(ev) * 100:.1f}%" if ev is not None else "Suppressed"
                market_text = f"{float(market_probability) * 100:.1f}%" if market_probability is not None else ("Not verified" if not provenance_ok else "Incomplete book")
                edge_text = f"{float(edge) * 100:+.1f}" if edge is not None else "N/A"
                fair_odds_text = f"{float(fair_odds):.2f}" if fair_odds is not None else "N/A"
                rating_text = "Missing (fallback 80)" if item.get("official_rating_missing") else str(item.get("official_rating"))
                days_text = "Missing (no adjustment)" if item.get("days_since_run_missing") else str(item.get("days_since_run"))
                lines.append(f"| {rank} | {item.get('horse', '')} | {rating_text} | {days_text} | {float(item['win_probability']) * 100:.1f}% | {market_text} | {edge_text} | {fair_odds_text} | {odds_text} | {ev_text} |")
        lines.append("")

    lines.extend([
        "## Interpretation",
        "",
        "- The model currently uses a simple rating-led heuristic with small age/recency adjustments; it is not trained or calibrated.",
        "- Races below 70% official-rating coverage are marked INSUFFICIENT DATA; horse rankings, win probabilities and model fair odds are withheld for those races.",
        "- In races at or above 70% coverage, a missing official rating receives a neutral fallback of 80 solely for the experimental calculation; it is explicitly labelled and must not be read as the horse's actual rating.",
        "- Missing days-since-run values receive neither the recent-run bonus nor the long-absence penalty; the report labels this neutral treatment explicitly.",
        "- Race rating-coverage labels describe completeness only; they are not calibrated prediction-confidence scores.",
        "- Market fair probabilities and model-versus-market edges require a complete field of valid decimal prices and a clean provenance audit for source name, retrieval timestamp, odds source, timezone-aware capture timestamp and pre-off timing.",
        "- Raw EV is suppressed unless the complete field has valid prices and the provenance gate passes. A passing timestamp audit does not independently prove that a provider's licence permits this use.",
        "- Model fair odds are the inverse of the experimental model probability; they are not evidence of an advantage.",
        "- Do not treat any output as a bet recommendation until suitable data rights, historical validation and out-of-sample calibration are established.",
        "- Example rows are fictional and must never be mistaken for real race information.",
        "",
    ])
    return "\n".join(lines)


def write_report(content: str, path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
