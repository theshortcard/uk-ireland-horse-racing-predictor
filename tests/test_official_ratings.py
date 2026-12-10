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


def test_name_normalization_is_exact_key_not_fuzzy():
    assert normalize_horse_name("  MÍSTY-Mountain  ") == "mistymountain"
    assert normalize_horse_name("Misty Mountain II") != normalize_horse_name("Misty Mountain")


def test_matches_only_same_region_and_rating_code():
    rows = [
        record(rating="118"),
        record(rating_code="CHASE", rating="125"),
        record(region="IRE", rating="99"),
    ]
    result = match_official_rating(
        runner(), rows, race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "MATCHED"
    assert result["record"]["rating"] == "118"


def test_duplicate_latest_records_are_rejected_as_ambiguous():
    rows = [record(), record(rating="119")]
    result = match_official_rating(
        runner(), rows, race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result == {"status": "AMBIGUOUS_MATCH", "record": None}


def test_future_effective_rating_is_blocked():
    result = match_official_rating(
        runner(), [record(effective_date="2026-12-06")],
        race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "FUTURE_EFFECTIVE_DATE_BLOCKED"
    assert result["record"] is None


def test_rating_retrieved_after_prediction_is_blocked_even_if_effective_earlier():
    result = match_official_rating(
        runner(), [record(retrieved_at="2026-12-05T10:01:00Z")],
        race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "NOT_AVAILABLE_AT_PREDICTION"


def test_latest_eligible_snapshot_wins_without_using_future_snapshot():
    rows = [
        record(rating="115", effective_date="2026-11-20", retrieved_at="2026-11-21T08:00:00Z"),
        record(rating="118", effective_date="2026-12-01", retrieved_at="2026-12-02T08:00:00Z"),
        record(rating="121", effective_date="2026-12-06", retrieved_at="2026-12-07T08:00:00Z"),
    ]
    result = match_official_rating(
        runner(), rows, race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "MATCHED"
    assert result["record"]["rating"] == "118"


def test_no_fuzzy_match_for_similar_but_different_horse_name():
    result = match_official_rating(
        runner(horse_name="Misty Mountain II"), [record()],
        race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "NO_EXACT_MATCH"


def test_invalid_region_or_rating_code_is_rejected():
    result = match_official_rating(
        runner(rating_code="NATIONAL_HUNT"), [record()],
        race_date="2026-12-05", prediction_at="2026-12-05T10:00:00Z"
    )
    assert result["status"] == "INVALID_RUNNER_KEY"
