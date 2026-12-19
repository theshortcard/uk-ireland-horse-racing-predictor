"""Validate a manually supplied, permission-cleared official-ratings CSV.

This is an offline staging utility only. It does not scrape, download, or
connect ratings to live predictions. The user must confirm source permissions.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import date, datetime
from pathlib import Path

REQUIRED_COLUMNS = {"horse_name", "region", "rating_code", "rating", "effective_date"}
VALID_REGIONS = {"GB", "IRE"}
VALID_RATING_CODES = {"FLAT", "AW", "CHASE", "HURDLE"}


def normalize_rows(rows: list[dict[str, str]], *, source: str, retrieved_at: str) -> list[dict]:
    """Validate CSV rows and attach one explicit source/retrieval timestamp."""
    if not source.strip():
        raise ValueError("source must be supplied")
    if not rows:
        raise ValueError("input CSV contains no rating records")
    try:
        retrieved = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("retrieved_at must be an ISO timestamp with timezone") from exc
    if retrieved.tzinfo is None or retrieved.utcoffset() is None:
        raise ValueError("retrieved_at must include a timezone offset")

    normalized = []
    for line_number, raw in enumerate(rows, start=2):
        missing = sorted(REQUIRED_COLUMNS - set(raw))
        if missing:
            raise ValueError(f"row {line_number}: missing columns: {', '.join(missing)}")
        name = str(raw.get("horse_name", "")).strip()
        region = str(raw.get("region", "")).strip().upper()
        code = str(raw.get("rating_code", "")).strip().upper()
        rating_raw = str(raw.get("rating", "")).strip()
        if not name:
            raise ValueError(f"row {line_number}: horse_name is blank")
        if region not in VALID_REGIONS:
            raise ValueError(f"row {line_number}: region must be GB or IRE")
        if code not in VALID_RATING_CODES:
            raise ValueError(f"row {line_number}: unsupported rating_code")
        try:
            rating = float(rating_raw)
        except ValueError as exc:
            raise ValueError(f"row {line_number}: rating must be numeric") from exc
        if not math.isfinite(rating) or rating < 0:
            raise ValueError(f"row {line_number}: rating must be finite and non-negative")
        try:
            effective = date.fromisoformat(str(raw.get("effective_date", "")).strip())
        except ValueError as exc:
            raise ValueError(f"row {line_number}: effective_date must be YYYY-MM-DD") from exc
        normalized.append({
            "horse_name": name,
            "region": region,
            "rating_code": code,
            "rating": str(int(rating)) if rating.is_integer() else str(rating),
            "effective_date": effective.isoformat(),
            "retrieved_at": retrieved.isoformat(),
            "source": source.strip(),
        })
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and stage a permitted official-ratings CSV.")
    parser.add_argument("--input", required=True, help="CSV with horse_name,region,rating_code,rating,effective_date")
    parser.add_argument("--output", required=True, help="Output normalized JSON path")
    parser.add_argument("--source", required=True, help="Exact source name or URL")
    parser.add_argument("--retrieved-at", required=True, help="Timezone-aware ISO timestamp when the file was obtained")
    args = parser.parse_args()

    with Path(args.input).open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    records = normalize_rows(rows, source=args.source, retrieved_at=args.retrieved_at)
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Validated {len(records)} official-rating record(s); no network requests made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
