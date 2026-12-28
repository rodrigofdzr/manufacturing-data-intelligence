"""The sample file, checked against figures worked out separately from this code."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

SAMPLE_FILE = Path(__file__).parent.parent / "data" / "sample_data.csv"


@pytest.fixture(scope="module")
def snapshot() -> PlantSnapshot:
    with SAMPLE_FILE.open("rb") as file:
        return analyze_file(file, SAMPLE_FILE.name, datetime(2026, 1, 1, 12, 0, tzinfo=UTC))


def test_report_has_the_expected_figures(snapshot: PlantSnapshot) -> None:
    report = build_results_report(snapshot)

    assert report["metrics"] == {
        "total_records": 2500,
        "average_cycle_time": 60.67,
        "total_defects": 382,
        "production_count_by_machine": {
            "MC-001": 259,
            "MC-002": 271,
            "MC-003": 262,
            "MC-004": 265,
            "MC-005": 266,
            "MC-006": 257,
            "MC-007": 279,
            "MC-008": 277,
        },
        "error_rate_percentage": 0.72,
    }
    assert report["parts"] == {"total_parts": 2369, "good_parts": 2136, "defective_parts": 233}
    assert report["data_quality"] == {
        "valid_records": 2482,
        "invalid_records": 18,
        "errors_by_code": {
            "missing_value": 9,
            "invalid_format": 2,
            "out_of_range": 6,
            "unknown_value": 0,
            "duplicate_record": 1,
        },
    }


def test_average_cycle_time_keeps_full_precision(snapshot: PlantSnapshot) -> None:
    assert metrics.average_cycle_time(snapshot) == pytest.approx(60.66601519628536, abs=1e-9)


def test_each_invalid_row_is_listed_once_with_its_only_error(snapshot: PlantSnapshot) -> None:
    listed = [
        (row.row_number, error.field, error.code)
        for row in snapshot.invalid_rows
        for error in row.errors
    ]

    assert listed == [
        (72, "Cycle Time", "missing_value"),
        (156, "Temperature", "missing_value"),
        (334, "Cycle Time", "out_of_range"),
        (385, "Cycle Time", "missing_value"),
        (421, "Timestamp", "invalid_format"),
        (667, "Temperature", "out_of_range"),
        (906, "Temperature", "missing_value"),
        (981, "Machine ID", "missing_value"),
        (1128, "Cycle Time", "missing_value"),
        (1211, "Defect Count", "out_of_range"),
        (1445, "Cycle Time", "out_of_range"),
        (1721, "Timestamp", "invalid_format"),
        (1765, "Temperature", "missing_value"),
        (1889, "Temperature", "out_of_range"),
        (1981, "Machine ID", "missing_value"),
        (2095, "Cycle Time", "missing_value"),
        (2211, "Defect Count", "out_of_range"),
        (2401, None, "duplicate_record"),
    ]
