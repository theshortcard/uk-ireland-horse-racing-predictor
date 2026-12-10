from src.official_ratings import match_official_rating, normalize_horse_name


def record(**overrides):
    row = {
        "horse_name": "Misty Mountain",
        "region": "GB",
        "rating_code": "HURDLE",
        "rating": "118",
        "effective_date": "2026-12-01",
        "retrieved_at": "2026-12-02T08:00:00Z",
        "source": "synthetic-test-fixture",
    }
    row.update(overrides)
    return row


def runner(**overrides):
    row = {"horse_name": "Misty Mountain", "region": "GB", "rating_code": "HURDLE"}
    row.update(overrides)
    return row


def match(rows, target=None):
    return match_official_rating(
        target or runner(), rows,
        race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )


def test_name_normalization_is_exact_key_not_fuzzy():
    assert normalize_horse_name("  MÍSTY-Mountain  ") == "mistymountain"
    assert normalize_horse_name("Misty Mountain II") != normalize_horse_name("Misty Mountain")


def test_matches_only_same_region_and_rating_code():
    result = match([
        record(rating="118"),
        record(rating_code="CHASE", rating="125"),
        record(region="IRE", rating="99"),
    ])
    assert result["status"] == "MATCHED"
    assert result["record"]["rating"] == "118"


def test_duplicate_latest_records_are_rejected_as_ambiguous():
    assert match([record(), record(rating="119")]) == {
        "status": "AMBIGUOUS_MATCH", "record": None
    }


def test_future_effective_rating_is_blocked():
    result = match([record(effective_date="2026-12-06")])
    assert result["status"] == "FUTURE_EFFECTIVE_DATE_BLOCKED"
    assert result["record"] is None


def test_rating_retrieved_after_prediction_is_blocked_even_if_effective_earlier():
    result = match([record(retrieved_at="2026-12-05T10:01:00Z")])
    assert result["status"] == "NOT_AVAILABLE_AT_PREDICTION"


def test_latest_eligible_snapshot_wins_without_using_future_snapshot():
    rows = [
        record(rating="115", effective_date="2026-11-20", retrieved_at="2026-11-21T08:00:00Z"),
        record(rating="118", effective_date="2026-12-01", retrieved_at="2026-12-02T08:00:00Z"),
        record(rating="121", effective_date="2026-12-06", retrieved_at="2026-12-07T08:00:00Z"),
    ]
    result = match(rows)
    assert result["status"] == "MATCHED"
    assert result["record"]["rating"] == "118"


def test_no_fuzzy_match_for_similar_but_different_horse_name():
    result = match(
        [record()], runner(horse_name="Misty Mountain II")
    )
    assert result["status"] == "NO_EXACT_MATCH"


def test_invalid_region_or_rating_code_is_rejected():
    result = match([record()], runner(rating_code="NATIONAL_HUNT"))
    assert result["status"] == "INVALID_RUNNER_KEY"


def test_non_numeric_negative_and_non_finite_ratings_are_rejected():
    for value in ("not-a-rating", "-1", "nan", "inf", True):
        result = match([record(rating=value)])
        assert result["status"] == "INCOMPLETE_SOURCE_RECORD"


def test_missing_source_is_rejected():
    result = match([record(source=" ")])
    assert result["status"] == "INCOMPLETE_SOURCE_RECORD"


def test_malformed_date_and_timezone_are_rejected():
    import pytest

    with pytest.raises(ValueError, match="effective_date"):
        match([record(effective_date="not-a-date")])
    with pytest.raises(ValueError, match="timezone"):
        match([record(retrieved_at="2026-12-02T08:00:00")])
