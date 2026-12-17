from src.audit_prediction_performance import audit_rows


def row(status="PUBLISHED", reconciliation="MATCHED", position="1", probability="0.25", time="14:00"):
    return {
        "date": "2026-12-10", "country": "GB", "course": "Newcastle",
        "off_time": time, "horse": "Misty", "prediction_status": status,
        "reconciliation_status": reconciliation, "result_finish_position": position,
        "win_probability": probability,
    }


def test_reports_coverage_and_finish_fields_without_performance_metrics():
    report, races = audit_rows([
        row(), row(status="WITHHELD", probability="", position=""),
        row(status="PUBLISHED", reconciliation="NO_MATCH", position="", time="15:00"),
    ])
    assert report["report_status"] == "UNVERIFIED_DIAGNOSTIC_ONLY"
    assert report["prediction_rows"] == 3
    assert report["matched_rows"] == 2
    assert report["unmatched_rows"] == 1
    assert report["published_rows_with_probability"] == 2
    assert report["matched_published_rows_with_probability"] == 1
    assert report["withheld_rows"] == 1
    assert report["finish_position_counts_among_matched"]["position_1"] == 1
    assert "strike_rate" in report["metrics_suppressed"]
    assert len(races) == 2


def test_withheld_runner_is_not_counted_as_published_probability():
    report, _ = audit_rows([row(status="WITHHELD", probability="0.4")])
    assert report["published_rows_with_probability"] == 0
    assert report["withheld_rows"] == 1


def test_unmatched_prediction_does_not_enter_matched_finish_counts():
    report, _ = audit_rows([row(reconciliation="NO_MATCH", position="1")])
    assert report["matched_rows"] == 0
    assert report["finish_position_counts_among_matched"] == {}
