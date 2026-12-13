from src.form_audit import parse_form, export_form_audit


def test_form_parser_uses_rightmost_three_as_most_recent():
    parsed = parse_form("3-21145")
    assert parsed == {
        "form_parse_status": "PARSED",
        "form_runs_available": 6,
        "form_recent_runs": "1 4 5",
        "form_recent_wins": 1,
        "form_recent_top3": 1,
        "form_recent_unplaced_0": 0,
        "form_recent_noncompletions": 0,
    }


def test_form_parser_keeps_non_completions_separate_from_finishing_positions():
    parsed = parse_form("F-P1U")
    assert parsed["form_parse_status"] == "PARSED"
    assert parsed["form_recent_runs"] == "P 1 U"
    assert parsed["form_recent_wins"] == 1
    assert parsed["form_recent_noncompletions"] == 2


def test_form_parser_handles_multi_character_codes_and_season_separators():
    parsed = parse_form("52/1-0PU3")
    assert parsed["form_parse_status"] == "PARSED"
    assert parsed["form_recent_runs"] == "0 PU 3"
    assert parsed["form_recent_unplaced_0"] == 1
    assert parsed["form_recent_noncompletions"] == 1


def test_form_parser_does_not_guess_unknown_symbols_or_missing_form():
    assert parse_form("1X2")["form_parse_status"] == "UNRECOGNISED"
    assert parse_form("-")["form_parse_status"] == "MISSING"
    assert parse_form("/-")["form_parse_status"] == "MISSING"


def test_form_audit_keeps_runner_identity_and_raw_form():
    rows = [{
        "date": "2026-12-13", "course": "Carlisle", "off_time": "12:02",
        "country": "GB", "race_id": "r1", "horse": "Example", "form": "2-11",
    }]
    result = export_form_audit(rows)[0]
    assert result["horse"] == "Example"
    assert result["form_raw"] == "2-11"
    assert result["form_recent_wins"] == 2
