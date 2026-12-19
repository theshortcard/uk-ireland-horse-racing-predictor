import pytest

from src.import_official_ratings import normalize_rows


def row(**overrides):
    value = {
        "horse_name": "Misty Mountain",
        "region": "GB",
        "rating_code": "HURDLE",
        "rating": "118",
        "effective_date": "2026-12-01",
    }
    value.update(overrides)
    return value


def test_normalizes_valid_record_and_attaches_provenance():
    result = normalize_rows(
        [row()], source="IHRB/BHA file supplied with permission",
        retrieved_at="2026-12-05T08:30:00Z",
    )
    assert result == [{
        "horse_name": "Misty Mountain",
        "region": "GB",
        "rating_code": "HURDLE",
        "rating": "118",
        "effective_date": "2026-12-01",
        "retrieved_at": "2026-12-05T08:30:00+00:00",
        "source": "IHRB/BHA file supplied with permission",
    }]


@pytest.mark.parametrize("changes", [
    {"region": "UK"},
    {"rating_code": "NATIONAL_HUNT"},
    {"rating": "-1"},
    {"rating": "nan"},
    {"rating": "inf"},
    {"effective_date": "not-a-date"},
    {"horse_name": " "},
])
def test_rejects_invalid_source_rows(changes):
    with pytest.raises(ValueError):
        normalize_rows([row(**changes)], source="test", retrieved_at="2026-12-05T08:30:00Z")


def test_rejects_missing_columns():
    with pytest.raises(ValueError, match="missing columns"):
        normalize_rows([{"horse_name": "Misty Mountain"}], source="test",
                       retrieved_at="2026-12-05T08:30:00Z")


def test_rejects_naive_retrieval_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        normalize_rows([row()], source="test", retrieved_at="2026-12-05T08:30:00")


def test_rejects_blank_source():
    with pytest.raises(ValueError, match="source"):
        normalize_rows([row()], source=" ", retrieved_at="2026-12-05T08:30:00Z")


def test_rejects_empty_csv():
    with pytest.raises(ValueError, match="no rating records"):
        normalize_rows([], source="test", retrieved_at="2026-12-05T08:30:00Z")
