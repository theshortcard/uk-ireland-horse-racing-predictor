from src.reconcile_results import reconcile


def card(horse="Misty", course="Newcastle", time="14:00"):
    return {"date":"2026-12-10","country":"GB","course":course,"off_time":time,
            "horse":horse,"model_win_probability":"0.4","prediction_status":"PUBLISHED"}


def result(horse="Misty", course="Newcastle", time="14:00"):
    return {"date":"2026-12-10","country":"GB","course":course,"off_time":time,
            "horse":horse,"finish_position":"1","result_status":"UNVERIFIED",
            "source_finish_code":"","runner_status":"RUNNER","result_source":"provider",
            "result_verified_at":""}


def test_exact_match_preserves_prediction_and_marks_result_unverified():
    rows, audit = reconcile([card()], [result()])
    assert audit["matched"] == 1
    assert rows[0]["model_win_probability"] == "0.4"
    assert rows[0]["result_finish_position"] == "1"
    assert rows[0]["reconciled_result_status"] == "UNVERIFIED"


def test_matches_scheduled_time_to_actual_time_with_seconds():
    rows, audit = reconcile([card(time="14:00")], [result(time="14:01:05")])
    assert rows[0]["reconciliation_status"] == "MATCHED"
    assert audit["matched"] == 1
    assert audit["race_time_matches"] == 1


def test_does_not_match_different_off_time_beyond_five_minutes_or_country():
    rows, audit = reconcile([card()], [dict(result(), off_time="14:06")])
    assert rows[0]["reconciliation_status"] == "NO_MATCH"
    assert audit["matched"] == 0
    rows, audit = reconcile([card()], [dict(result(), country="IRE")])
    assert rows[0]["reconciliation_status"] == "NO_MATCH"


def test_normalizes_punctuation_and_case_in_course_and_horse():
    rows, audit = reconcile(
        [card("MISTY'S LAD", "Newcastle")],
        [result("Misty’s Lad", "NEWCASTLE")],
    )
    assert rows[0]["reconciliation_status"] == "MATCHED"


def test_duplicate_result_horse_is_ambiguous():
    rows, audit = reconcile([card()], [result(), result()])
    assert rows[0]["reconciliation_status"] == "AMBIGUOUS_RESULT"
    assert audit["matched"] == 0


def test_duplicate_prediction_horse_is_ambiguous_after_first_match():
    rows, audit = reconcile([card(), card()], [result()])
    assert [row["reconciliation_status"] for row in rows] == ["MATCHED", "AMBIGUOUS_PREDICTION"]


def test_does_not_use_race_ids_to_match():
    prediction = dict(card(), race_id="different-card-provider-id")
    result_row = dict(result(), race_id="different-results-provider-id")
    rows, audit = reconcile([prediction], [result_row])
    assert rows[0]["reconciliation_status"] == "MATCHED"


def test_ambiguous_nearby_race_times_are_not_joined():
    predictions = [card(time="14:00")]
    results = [result(time="14:01"), result(time="14:02")]
    rows, audit = reconcile(predictions, results)
    assert rows[0]["reconciliation_status"] == "AMBIGUOUS_RACE_TIME"
    assert audit["matched"] == 0

def test_matches_all_weather_course_suffix_to_plain_course_name():
    rows, audit = reconcile(
        [card("Misty", "Southwell (AW)", "14:00")],
        [result("Misty", "Southwell", "14:01:05")],
    )
    assert rows[0]["reconciliation_status"] == "MATCHED"
    assert audit["race_time_matches"] == 1


def test_all_weather_suffix_normalization_is_case_and_space_insensitive():
    rows, audit = reconcile(
        [card("Misty", "Kempton ( aw )", "14:00")],
        [result("Misty", "KEMPTON", "14:00")],
    )
    assert rows[0]["reconciliation_status"] == "MATCHED"
    assert audit["matched"] == 1



def test_audits_result_only_non_runners_and_additional_runners():
    predictions = [card("Misty")]
    results = [
        result("Misty"),
        dict(result("Absent NR"), runner_status="NON_RUNNER", source_run_status="non_runner",
             source_finish_code="NR", finish_position=""),
        dict(result("Absent Runner"), runner_status="RUNNER", source_run_status="ran",
             source_finish_code="", finish_position="7"),
    ]
    rows, audit = reconcile(predictions, results)
    assert rows[0]["reconciliation_status"] == "MATCHED"
    assert audit["matched"] == 1
    assert audit["result_only_rows"] == 2
    assert audit["result_only_non_runners"] == 1
    assert audit["result_only_runners"] == 1
    assert audit["result_only_other_status"] == 0


def test_unknown_result_only_status_is_kept_separate():
    rows, audit = reconcile(
        [card("Misty")],
        [result("Misty"), dict(result("Unknown"), runner_status="", source_run_status="")],
    )
    assert audit["result_only_rows"] == 1
    assert audit["result_only_other_status"] == 1
