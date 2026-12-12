from src.import_theracingapi_racecards import (\n    convert_payload, OUTPUT_COLUMNS, write_missing_rating_report,\n    write_feature_completeness_report,\n)


def test_importer_maps_declared_gb_and_ire_runners_without_inventing_odds():
    payload = {
        "racecards": [
            {
                "race_id": "gb-1", "date": "2026-11-29", "course": "Carlisle",
                "off_time": "2:43", "off_dt": "2026-11-29T14:43:00+00:00",
                "region": "GB", "race_status": "declared", "type": "Chase", "rating_band": "0-100",
                "runners": [
                    {"number": "1", "horse": "Runner A", "age": "6", "ofr": "105", "last_run": "23"},
                    {"number": "NR", "horse": "Non Runner", "age": "7", "ofr": "94", "last_run": "13"},
                    {"number": "R12", "horse": "Reserve", "age": "5", "ofr": "80", "last_run": "30"},
                ],
            },
            {
                "race_id": "ire-1", "date": "2026-11-29", "course": "Fairyhouse",
                "off_time": "1:00", "off_dt": "2026-11-29T13:00:00+00:00",
                "region": "IRE", "race_status": "declared", "type": "Hurdle", "rating_band": "0-120",
                "runners": [
                    {"number": "1", "horse": "Runner B", "age": "8", "ofr": "120", "last_run": "40"},
                ],
            },
            {
                "race_id": "abandoned", "date": "2026-11-29", "course": "Leicester",
                "off_time": "12:00", "off_dt": "2026-11-29T12:00:00+00:00",
                "region": "GB", "race_status": "abandoned", "runners": [
                    {"number": "1", "horse": "Do Not Include", "age": "5", "ofr": "90", "last_run": "10"}
                ],
            },
        ]
    }
    metadata = {"retrieved_at": "2026-11-28T03:56:38Z"}

    rows, counts = convert_payload(payload, metadata)

    assert [row["horse"] for row in rows] == ["Runner A", "Runner B"]
    assert rows[0]["country"] == "GB"
    assert rows[1]["country"] == "IRE"
    assert rows[0]["off_time"] == "14:43"
    assert rows[0]["race_type"] == "Chase"
    assert rows[0]["rating_band"] == "0-100"
    assert rows[0]["official_rating"] == "105"
    assert rows[0]["days_since_run"] == "23"
    assert rows[0]["odds_decimal"] == ""
    assert rows[0]["odds_source"] == ""
    assert rows[0]["source_name"] == "The Racing API free racecards"
    assert rows[0]["retrieved_at"] == "2026-11-28T03:56:38Z"
    assert counts["races_seen"] == 3
    assert counts["races_skipped_not_declared"] == 1
    assert counts["races_skipped_unknown_region"] == 0
    assert counts["races_included"] == 2
    assert counts["runner_objects_seen"] == 4
    assert counts["non_runners_excluded"] == 1
    assert counts["reserves_excluded"] == 1
    assert counts["runners_included"] == 2
    assert counts["missing_official_ratings"] == 0
    assert counts["missing_days_since_run"] == 0
    assert [race["rating_coverage_pct"] for race in counts["rating_coverage_by_race"]] == [100.0, 100.0]
    assert counts["rating_coverage_by_region_and_race_type"] == {
        "GB | Chase | 0-100": {
            "runners": 1, "rated_runners": 1, "missing_ratings": 0, "rating_coverage_pct": 100.0,
        },
        "IRE | Hurdle | 0-120": {
            "runners": 1, "rated_runners": 1, "missing_ratings": 0, "rating_coverage_pct": 100.0,
        },
    }
    assert set(rows[0]) == set(OUTPUT_COLUMNS)


def test_importer_converts_provider_dash_rating_and_form_to_blank():
    payload = {"racecards": [{
        "race_id": "r1", "date": "2026-11-29", "course": "Ascot",
        "off_dt": "2026-11-29T13:00:00+00:00", "region": "GB",
        "race_status": "declared",
        "runners": [{"number": "1", "horse": "Unrated", "age": "5", "ofr": "-", "last_run": "-"}],
    }]}
    rows, counts = convert_payload(payload, {"retrieved_at": "2026-11-28T03:56:38Z"})
    assert rows[0]["official_rating"] == ""
    assert rows[0]["days_since_run"] == ""
    assert counts["missing_official_ratings"] == 1
    assert counts["missing_days_since_run"] == 1


def test_importer_rejects_missing_or_naive_retrieval_timestamp():
    payload = {"racecards": []}
    try:
        convert_payload(payload, {"retrieved_at": "2026-11-28T03:56:38"})
    except ValueError as exc:
        assert "timezone offset" in str(exc)
    else:
        raise AssertionError("Expected timezone-aware retrieval timestamp")


def test_importer_rejects_ambiguous_race_off_time():
    payload = {
        "racecards": [{
            "race_id": "r1", "date": "2026-11-29", "course": "Carlisle",
            "off_time": "2:43", "region": "GB", "race_status": "declared",
            "runners": [{"number": "1", "horse": "Runner A"}],
        }]
    }
    try:
        convert_payload(payload, {"retrieved_at": "2026-11-28T03:56:38Z"})
    except ValueError as exc:
        assert "off_dt" in str(exc)
    else:
        raise AssertionError("Expected ValueError for missing off_dt")



def test_importer_counts_only_finite_nonnegative_numeric_official_ratings():
    payload = {"racecards": [{
        "race_id": "r2", "date": "2026-11-29", "course": "Ascot",
        "off_dt": "2026-11-29T13:00:00+00:00", "region": "GB",
        "race_status": "declared", "type": "Flat", "rating_band": "0-90",
        "runners": [
            {"number": "1", "horse": "Valid", "ofr": "88"},
            {"number": "2", "horse": "Text", "ofr": "unknown"},
            {"number": "3", "horse": "Negative", "ofr": "-1"},
            {"number": "4", "horse": "Infinite", "ofr": "inf"},
            {"number": "5", "horse": "Missing", "ofr": "-"},
        ],
    }]}
    rows, counts = convert_payload(payload, {"retrieved_at": "2026-11-28T03:56:38Z"})

    assert [row["official_rating"] for row in rows] == ["88", "", "", "", ""]
    assert counts["missing_official_ratings"] == 4
    assert counts["rating_coverage_by_race"][0]["runners_included"] == 5
    assert counts["rating_coverage_by_race"][0]["rated_runners"] == 1
    assert counts["rating_coverage_by_race"][0]["rating_coverage_pct"] == 20.0
    assert counts["rating_coverage_by_region_and_race_type"]["GB | Flat | 0-90"]["rating_coverage_pct"] == 20.0


def test_missing_rating_audit_separates_expected_conditions_from_review_cases():
    payload = {"racecards": [{
        "race_id": "r3", "date": "2026-12-11", "course": "Bangor",
        "race_name": "Novices' Hurdle", "off_dt": "2026-12-11T12:00:00+00:00",
        "region": "GB", "race_status": "declared", "type": "Hurdle",
        "runners": [
            {"number": "1", "horse": "Unrated Novice", "ofr": "-", "last_run": "25", "form": "34"},
        ],
    }, {
        "race_id": "r4", "date": "2026-12-11", "course": "Ascot",
        "race_name": "Handicap Stakes", "off_dt": "2026-12-11T13:00:00+00:00",
        "region": "GB", "race_status": "declared", "type": "Flat",
        "rating_band": "0-90",
        "runners": [
            {"number": "1", "horse": "Unrated Established", "ofr": "-", "last_run": "12", "form": "123"},
            {"number": "2", "horse": "Possible Debutant", "ofr": "-", "last_run": "-", "form": "-"},
        ],
    }]}

    rows, counts = convert_payload(payload, {"retrieved_at": "2026-12-10T16:00:00Z"})

    assert len(rows) == 3
    assert all(row["official_rating"] == "" for row in rows)
    assert counts["missing_official_ratings"] == 3
    assert counts["missing_rating_classification"] == {
        "likely_expected_race_conditions": 1,
        "possible_debutant_no_form_data": 1,
        "needs_review_unrated_outside_recognised_conditions": 1,
    }
    review = {row["horse"]: row["classification"] for row in counts["missing_rating_review_rows"]}
    assert review == {
        "Unrated Novice": "likely_expected_race_conditions",
        "Unrated Established": "needs_review_unrated_outside_recognised_conditions",
        "Possible Debutant": "possible_debutant_no_form_data",
    }


def test_missing_rating_report_is_human_readable_and_keeps_classifications_cautious(tmp_path):
    payload = {"racecards": [{
        "race_id": "r5", "date": "2026-12-11", "course": "Bangor",
        "race_name": "Novices' Hurdle", "off_dt": "2026-12-11T12:00:00+00:00",
        "region": "GB", "race_status": "declared",
        "runners": [
            {"number": "1", "horse": "Novice Runner", "ofr": "-", "last_run": "20", "form": "45"},
        ],
    }, {
        "race_id": "r6", "date": "2026-12-11", "course": "Ascot",
        "race_name": "Handicap Stakes", "off_dt": "2026-12-11T13:00:00+00:00",
        "region": "GB", "race_status": "declared",
        "runners": [
            {"number": "1", "horse": "Review Runner", "ofr": "-", "last_run": "12", "form": "123"},
            {"number": "2", "horse": "Possible Debutant", "ofr": "-", "last_run": "-", "form": "-"},
        ],
    }]}
    _, counts = convert_payload(payload, {"retrieved_at": "2026-12-10T16:00:00Z"})
    output = tmp_path / "missing-ratings.md"

    write_missing_rating_report(counts, output)
    report = output.read_text(encoding="utf-8")

    assert "# Missing official ratings audit" in report
    assert "Official ratings remain blank" in report
    assert "Novice Runner" in report
    assert "Review Runner" in report
    assert "Possible Debutant" in report
    assert "Needs review: unrated outside recognised conditions" in report
    assert "not proof the horse has never raced" in report

def test_missing_official_rating_records_alternative_rating_fields_for_audit_only(tmp_path):
    payload = {"racecards": [{
        "race_id": "r7", "date": "2026-12-11", "course": "Ascot",
        "race_name": "Handicap Stakes", "off_dt": "2026-12-11T13:00:00+00:00",
        "region": "GB", "race_status": "declared",
        "runners": [
            {"number": "1", "horse": "Unrated Runner", "ofr": "-", "rpr": "112", "ts": "98"},
        ],
    }]}
    _, counts = convert_payload(payload, {"retrieved_at": "2026-12-10T16:00:00Z"})
    output = tmp_path / "missing-ratings.md"

    assert counts["missing_rating_review_rows"][0]["rating_like_fields"] == {"rpr": "112", "ts": "98"}
    write_missing_rating_report(counts, output)
    report = output.read_text(encoding="utf-8")
    assert "Other rating-like fields in the feed" in report
    assert "| rpr | 1 | 112 |" in report
    assert "| ts | 1 | 98 |" in report
    assert "not mapped to official ratings or used by the model" in report
    assert counts["missing_official_ratings"] == 1




def test_importer_preserves_race_and_runner_features_for_audit_only(tmp_path):
    payload = {"racecards": [{
        "race_id": "feature-race", "date": "2026-12-13", "course": "Carlisle",
        "off_dt": "2026-12-13T12:02:00+00:00", "region": "GB",
        "race_status": "declared", "type": "Hurdle", "rating_band": "",
        "race_name": "Novices' Hurdle", "race_class": "Class 4",
        "distance_f": "17.0", "going": "Good To Soft", "surface": "Turf",
        "age_band": "4yo+", "pattern": "", "prize": "£5,446",
        "sex_restriction": "",
        "runners": [{
            "number": "1", "horse": "Feature Runner", "age": "5",
            "ofr": "105", "last_run": "47", "form": "12-1",
            "trainer": "Trainer A", "jockey": "Jockey B",
            "lbs": "161", "draw": "0", "headgear": "h",
        }],
    }]}
    rows, counts = convert_payload(payload, {"retrieved_at": "2026-12-12T04:43:45Z"})
    runner = rows[0]

    assert runner["form"] == "12-1"
    assert runner["trainer"] == "Trainer A"
    assert runner["jockey"] == "Jockey B"
    assert runner["weight_lbs"] == "161"
    assert runner["draw"] == "0"
    assert runner["headgear"] == "h"
    assert runner["race_name"] == "Novices' Hurdle"
    assert runner["race_class"] == "Class 4"
    assert runner["distance_f"] == "17.0"
    assert runner["going"] == "Good To Soft"
    assert runner["surface"] == "Turf"
    assert runner["age_band"] == "4yo+"
    assert counts["feature_completeness"]["form"]["coverage_pct"] == 100.0
    assert counts["feature_completeness"]["trainer"]["populated"] == 1
    assert counts["feature_completeness"]["pattern"]["missing"] == 1
    assert set(runner) == set(OUTPUT_COLUMNS)

    output = tmp_path / "feature-audit.md"
    write_feature_completeness_report(counts, output)
    report = output.read_text(encoding="utf-8")
    assert "# Racecard feature completeness audit" in report
    assert "not used by the prediction model" in report
    assert "trainer" in report
