from src.report import build_report


def _verified_row(horse, rating):
    return {
        "race_id": "EDGE1", "date": "2026-11-20", "course": "Ascot",
        "off_time": "13:00", "country": "GB", "horse": horse,
        "horse_age": "5", "official_rating": str(rating), "odds_decimal": "2.0",
        "source_name": "Permitted test feed", "retrieved_at": "2026-11-20T12:35:00Z",
        "odds_source": "Permitted test feed", "odds_captured_at": "2026-11-20T12:30:00Z",
    }


def test_report_does_not_merge_reused_race_ids():
    rows = [
        {"race_id": "123", "date": "2026-01-01", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner A", "horse_age": "5", "official_rating": "100", "odds_decimal": "2.0"},
        {"race_id": "123", "date": "2026-01-02", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner B", "horse_age": "5", "official_rating": "100", "odds_decimal": "2.0"},
    ]
    report = build_report(rows, [])
    assert "Races processed: 2" in report
    assert report.count("### 123 — Ascot") == 2


def test_unverified_prices_suppress_market_edge_and_ev():
    rows = [
        {"race_id": "EDGE1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner A", "horse_age": "5", "official_rating": "110", "odds_decimal": "2.0"},
        {"race_id": "EDGE1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner B", "horse_age": "5", "official_rating": "90", "odds_decimal": "4.0"},
    ]
    report = build_report(rows, [])
    assert "PRICE PROVENANCE GATE: BLOCKED" in report
    assert "Not verified" in report
    assert "Suppressed" in report
    assert "| + " not in report


def test_verified_complete_market_can_show_edge_and_ev():
    report = build_report([_verified_row("Runner A", 110), _verified_row("Runner B", 90)], [])
    assert "Price provenance gate: PASSED" in report
    assert "Market fair %" in report
    assert "Edge (pp)" in report
    assert "Model fair odds" in report
    assert "Incomplete book" not in report
    assert "Suppressed" not in report


def test_report_shows_missing_rating_coverage_and_fallback_clearly():
    rows = [
        {"race_id": "MISS1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Rated", "horse_age": "5", "official_rating": "100", "odds_decimal": ""},
        {"race_id": "MISS1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Unrated", "horse_age": "5", "official_rating": "-", "odds_decimal": ""},
    ]
    report = build_report(rows, [])
    assert "Official-rating coverage: 1/2 (50.0%)" in report
    assert "Runners with missing official ratings: 1" in report
    assert "OFFICIAL-RATING LIMITATION" in report
    assert "Official-rating coverage: 1/2 (50.0%) — Low" in report
    assert "**INSUFFICIENT DATA" in report
    assert "| Rank | Horse |" not in report
    assert "Model win %" not in report
    assert "not a calibrated confidence rating" in report



def test_zero_rating_coverage_withholds_all_model_rankings():
    rows = [
        {"race_id": "ZERO1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner A", "horse_age": "5", "official_rating": "", "odds_decimal": ""},
        {"race_id": "ZERO1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Runner B", "horse_age": "5", "official_rating": "--", "odds_decimal": ""},
    ]
    report = build_report(rows, [])
    assert "Official-rating coverage: 0/2 (0.0%) — Low" in report
    assert "**INSUFFICIENT DATA" in report
    assert "Runner A" in report and "Runner B" in report
    assert "| Rank | Horse |" not in report
    assert "Model win %" not in report
    assert "| Model fair odds |" not in report


def test_seventy_percent_rating_coverage_keeps_labeled_experimental_ranking():
    rows = [
        {"race_id": "EDGE70", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": f"Runner {i}", "horse_age": "5",
         "official_rating": "100" if i <= 7 else "", "odds_decimal": ""}
        for i in range(1, 11)
    ]
    report = build_report(rows, [])
    assert "Official-rating coverage: 7/10 (70.0%) — Partial" in report
    assert "**INSUFFICIENT DATA" not in report
    assert "| Rank | Horse |" in report
    assert "Model win %" in report



def test_report_discloses_missing_days_since_run_and_neutral_treatment():
    rows = [
        {"race_id": "DAYS1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": f"Runner {i}", "horse_age": "5", "official_rating": "100",
         "days_since_run": "" if i == 1 else "20", "odds_decimal": ""}
        for i in range(1, 11)
    ]
    report = build_report(rows, [])
    assert "Runners with missing days-since-run data: 1" in report
    assert "RECENCY DATA LIMITATION" in report
    assert "No recent-run bonus or long-absence penalty" in report
    assert "Days since run" in report
    assert "Missing (no adjustment)" in report



def test_report_adds_manual_checklist_for_every_missing_rating():
    rows = [
        {"race_id": "CHECK1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Rated Runner", "horse_age": "5", "official_rating": "100", "odds_decimal": ""},
        {"race_id": "CHECK1", "date": "2026-11-20", "course": "Ascot", "off_time": "13:00", "country": "GB",
         "horse": "Missing One", "horse_age": "5", "official_rating": "", "rating_band": "0-100", "race_type": "Chase", "odds_decimal": ""},
        {"race_id": "CHECK2", "date": "2026-11-20", "course": "Fairyhouse", "off_time": "14:00", "country": "IRE",
         "horse": "Missing Two", "horse_age": "6", "official_rating": "--", "rating_band": "", "race_type": "Hurdle", "odds_decimal": ""},
    ]
    report = build_report(rows, [])
    assert "## Official-rating checks" in report
    assert "2 runner(s) have no usable official rating" in report
    assert "1 in races with no published rating band and 1 in races with a rating band" in report
    assert "| 2026-11-20 | Ascot | 13:00 | GB | Chase | 0-100 | Missing One | Check feed/source |" in report
    assert "| 2026-11-20 | Fairyhouse | 14:00 | IRE | Hurdle | None supplied | Missing Two | Optional lookup |" in report
    assert "Rated Runner" not in report.split("## Manual official-rating checks", 1)[1].split("## Race predictions", 1)[0]
    assert "Do not treat any blank as zero" in report
