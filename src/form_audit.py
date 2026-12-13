"""Research-only parser for UK/Irish racecard form strings.

The parser reads the newest runs from the right-hand side. It emits descriptive
counts only; these fields are not model inputs and do not imply ability.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
import re

# Multi-character codes must be matched before their single-character prefixes.
KNOWN_CODES = ("PU", "UR", "BD", "RO", "SU", "CO", "HR")
SINGLE_CODES = set("0123456789BFCDLOPRSUV")
TOKEN_RE = re.compile(r"PU|UR|BD|RO|SU|CO|HR|[0-9BFCDLOPRSUV]", re.IGNORECASE)


def parse_form(form: str, recent_n: int = 3) -> dict[str, object]:
    """Parse form without assuming that a non-completion is a poor performance."""
    raw = (form or "").strip().upper()
    if not raw or raw in {"-", "--", "—", "N/A", "NA", "NULL", "NONE"} or all(char in "-/ ., —" for char in raw):
        return {
            "form_parse_status": "MISSING",
            "form_runs_available": 0,
            "form_recent_runs": "",
            "form_recent_wins": "",
            "form_recent_top3": "",
            "form_recent_unplaced_0": "",
            "form_recent_noncompletions": "",
        }

    tokens: list[str] = []
    position = 0
    for match in TOKEN_RE.finditer(raw):
        gap = raw[position:match.start()]
        if any(char not in "-/ .," for char in gap):
            return _unparsed()
        token = match.group(0).replace(" ", "")
        tokens.append(token)
        position = match.end()
    if any(char not in "-/ .," for char in raw[position:]) or not tokens:
        return _unparsed()

    recent = tokens[-recent_n:]
    numeric = [int(token) for token in recent if len(token) == 1 and token.isdigit()]
    noncompletion_codes = {"P", "PU", "F", "U", "UR", "R", "B", "BD", "S", "SU", "C", "CO", "D", "L", "O", "RO", "HR"}
    return {
        "form_parse_status": "PARSED",
        "form_runs_available": len(tokens),
        "form_recent_runs": " ".join(recent),
        "form_recent_wins": sum(token == "1" for token in recent),
        "form_recent_top3": sum(token in {"1", "2", "3"} for token in recent),
        "form_recent_unplaced_0": sum(token == "0" for token in recent),
        "form_recent_noncompletions": sum(token in noncompletion_codes for token in recent),
    }


def _unparsed() -> dict[str, object]:
    return {
        "form_parse_status": "UNRECOGNISED",
        "form_runs_available": "",
        "form_recent_runs": "",
        "form_recent_wins": "",
        "form_recent_top3": "",
        "form_recent_unplaced_0": "",
        "form_recent_noncompletions": "",
    }


def export_form_audit(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    for row in rows:
        output.append({
            "date": row.get("date", ""),
            "course": row.get("course", ""),
            "off_time": row.get("off_time", ""),
            "country": row.get("country", ""),
            "race_id": row.get("race_id", ""),
            "horse": row.get("horse", ""),
            "form_raw": row.get("form", ""),
            **parse_form(row.get("form", "")),
        })
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a research-only form-string audit.")
    parser.add_argument("--input", required=True, help="Imported racecard runner CSV")
    parser.add_argument("--output", required=True, help="Output research-only form CSV")
    args = parser.parse_args()

    with Path(args.input).open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    output = export_form_audit(rows)
    fields = list(output[0]) if output else [
        "date", "course", "off_time", "country", "race_id", "horse", "form_raw",
        "form_parse_status", "form_runs_available", "form_recent_runs",
        "form_recent_wins", "form_recent_top3", "form_recent_unplaced_0",
        "form_recent_noncompletions",
    ]
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output)
    parsed = sum(row["form_parse_status"] == "PARSED" for row in output)
    missing = sum(row["form_parse_status"] == "MISSING" for row in output)
    unrecognised = len(output) - parsed - missing
    print(f"Form audit: {len(output)} runners; {parsed} parsed, {missing} missing, {unrecognised} unrecognised.")
    print("Research only: no form fields are used to rank runners or calculate probabilities.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
