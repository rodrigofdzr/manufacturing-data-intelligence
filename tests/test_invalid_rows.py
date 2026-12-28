"""Rows with problems go in; Invalid Rows with their reasons come out."""

import csv
from datetime import UTC, datetime
from pathlib import Path

import pytest

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.data_errors import DataErrorCode
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot
from manufacturing_data_intelligence.core.validation import DEFAULT_RULES, ValidationRules

GENERATED_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
VALID_ROW = {
    "Timestamp": "2026-01-01 08:00:00",
    "Machine ID": "MC-001",
    "Product ID": "PRD-001",
    "Cycle Time": "10.0",
    "Production Status": "Completed",
    "Defect Count": "0",
    "Temperature": "40.0",
}


def analyze(
    folder: Path, *changes: dict[str, str], rules: ValidationRules = DEFAULT_RULES
) -> PlantSnapshot:
    """Analyze one row per argument. Each is a valid row with the given values changed."""
    source = folder / "production.csv"
    with source.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(VALID_ROW))
        writer.writeheader()
        writer.writerows(VALID_ROW | change for change in changes)
    with source.open("rb") as file:
        return analyze_file(file, source.name, GENERATED_AT, rules)


def found_errors(snapshot: PlantSnapshot) -> list[tuple[int, str | None, str]]:
    """List every error as row number, field and code."""
    return [
        (row.row_number, error.field, error.code)
        for row in snapshot.invalid_rows
        for error in row.errors
    ]


@pytest.mark.parametrize("column", list(VALID_ROW))
@pytest.mark.parametrize("blank", ["", "  "])
def test_blank_value_is_missing(tmp_path: Path, column: str, blank: str) -> None:
    snapshot = analyze(tmp_path, {column: blank})

    assert found_errors(snapshot) == [(1, column, "missing_value")]


def test_invalid_row_is_left_out_of_every_production_figure(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {"Timestamp": "2026-01-01 08:00:00"},
        {"Timestamp": "2026-01-01 08:01:00", "Defect Count": "3", "Temperature": ""},
        {"Timestamp": "2026-01-01 08:02:00", "Machine ID": "MC-002", "Cycle Time": ""},
        {"Timestamp": "2026-01-01 08:03:00"},
    )

    assert metrics.total_records(snapshot) == 4
    assert metrics.error_rate_percentage(snapshot) == 50.0
    assert metrics.production_count_by_machine(snapshot) == {"MC-001": 2}
    assert metrics.total_parts(snapshot) == 2
    assert metrics.total_defects(snapshot) == 0
    assert metrics.average_cycle_time(snapshot) == 10.0


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("Timestamp", "invalid_timestamp"),
        ("Timestamp", "2026-02-30 08:00:00"),
        ("Timestamp", "01/02/2026 08:00:00"),
        # Python would read a date alone as midnight, which nobody wrote.
        ("Timestamp", "2026-01-01"),
        # Milliseconds for a day in 2025, which Python would read as the first day of 1767.
        ("Timestamp", "1767010100000"),
        ("Cycle Time", "fast"),
        ("Cycle Time", "nan"),
        ("Cycle Time", "inf"),
        ("Cycle Time", "-Infinity"),
        ("Cycle Time", "1e999"),
        ("Cycle Time", "47,72"),
        ("Temperature", "NaN"),
        ("Defect Count", "1.5"),
        ("Defect Count", "1.0"),
        ("Defect Count", "nan"),
        ("Defect Count", "none"),
        # Python reads these as numbers too, but in a data file they are more likely a mistake.
        ("Cycle Time", "1_000"),
        ("Temperature", "4_0.5"),
        ("Defect Count", "1_0"),
        ("Cycle Time", "\u0664\u0662"),
        ("Defect Count", "\u0664"),
        # Invisible NUL characters, which a logger can leave behind when it loses power.
        ("Timestamp", "2026-01-01 08:00:00\0"),
        ("Machine ID", "MC-001\0"),
        ("Cycle Time", "10.0\0"),
        ("Production Status", "Completed\0"),
    ],
)
def test_unreadable_value_is_a_format_error(tmp_path: Path, column: str, value: str) -> None:
    snapshot = analyze(tmp_path, {column: value})

    assert found_errors(snapshot) == [(1, column, "invalid_format")]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("Timestamp", "2026-01-01T08:00:00"),
        ("Timestamp", "2026-01-01T08:00:00Z"),
        ("Timestamp", "2026-01-01 08:00:00.250+02:00"),
        ("Cycle Time", "10"),
        ("Cycle Time", "1.05e1"),
        ("Defect Count", "+2"),
    ],
)
def test_other_ways_to_write_a_value_are_accepted(tmp_path: Path, column: str, value: str) -> None:
    assert found_errors(analyze(tmp_path, {column: value})) == []


@pytest.mark.parametrize("status", ["completed", "COMPLETED", "Paused", "1"])
def test_status_that_is_not_an_exact_match_is_unknown(tmp_path: Path, status: str) -> None:
    snapshot = analyze(tmp_path, {"Production Status": status})

    assert found_errors(snapshot) == [(1, "Production Status", "unknown_value")]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("Cycle Time", "-0.01"),
        ("Defect Count", "-1"),
        ("Temperature", "-0.01"),
        ("Temperature", "100.01"),
        # One more than the largest whole number that every JSON reader keeps exact.
        ("Cycle Time", "9007199254740992"),
        ("Defect Count", "9007199254740992"),
    ],
)
def test_value_outside_the_default_limits_is_out_of_range(
    tmp_path: Path, column: str, value: str
) -> None:
    snapshot = analyze(tmp_path, {column: value})

    assert found_errors(snapshot) == [(1, column, "out_of_range")]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("Cycle Time", "0"),
        ("Defect Count", "0"),
        ("Temperature", "0"),
        ("Temperature", "100"),
        ("Cycle Time", "9007199254740991"),
        ("Defect Count", "9007199254740991"),
    ],
)
def test_value_exactly_on_a_limit_is_accepted(tmp_path: Path, column: str, value: str) -> None:
    assert found_errors(analyze(tmp_path, {column: value})) == []


def test_limits_can_be_configured(tmp_path: Path) -> None:
    rules = ValidationRules(
        min_cycle_time=5, min_defect_count=1, min_temperature=-20, max_temperature=30.5
    )

    snapshot = analyze(
        tmp_path,
        {"Cycle Time": "5", "Defect Count": "1", "Temperature": "-20"},
        {"Cycle Time": "4.9", "Defect Count": "0", "Temperature": "30.6"},
        rules=rules,
    )

    assert [(error.field, error.message) for error in snapshot.invalid_rows[0].errors] == [
        ("Cycle Time", "Must be >= 5"),
        ("Defect Count", "Must be >= 1"),
        ("Temperature", "Must be <= 30.5"),
    ]
    assert snapshot.invalid_rows[0].row_number == 2


def test_row_lists_the_first_problem_of_every_field_with_its_original_value(
    tmp_path: Path,
) -> None:
    snapshot = analyze(
        tmp_path,
        {
            "Timestamp": " yesterday ",
            "Machine ID": "",
            "Cycle Time": " -5",
            "Production Status": "paused",
            "Defect Count": "-1.5",
            "Temperature": "145.0",
        },
    )

    assert [
        (error.field, error.code, error.raw_value) for error in snapshot.invalid_rows[0].errors
    ] == [
        ("Timestamp", "invalid_format", " yesterday "),
        ("Machine ID", "missing_value", ""),
        ("Cycle Time", "out_of_range", " -5"),
        ("Production Status", "unknown_value", "paused"),
        ("Defect Count", "invalid_format", "-1.5"),
        ("Temperature", "out_of_range", "145.0"),
    ]
    assert metrics.error_rate_percentage(snapshot) == 100.0


def test_every_error_type_is_counted_even_at_zero(tmp_path: Path) -> None:
    clean = analyze(tmp_path, {})
    broken = analyze(tmp_path, {"Cycle Time": "", "Temperature": ""}, {"Defect Count": "x"})

    assert metrics.errors_by_code(clean) == {
        "missing_value": 0,
        "invalid_format": 0,
        "out_of_range": 0,
        "unknown_value": 0,
        "duplicate_record": 0,
    }
    assert metrics.errors_by_code(broken) == {
        "missing_value": 2,
        "invalid_format": 1,
        "out_of_range": 0,
        "unknown_value": 0,
        "duplicate_record": 0,
    }
    assert metrics.valid_records(broken) == 0
    assert metrics.invalid_records(broken) == 2


def test_values_are_trimmed(tmp_path: Path) -> None:
    padded = {column: f"  {value}\t" for column, value in VALID_ROW.items()}

    snapshot = analyze(tmp_path, padded)

    assert found_errors(snapshot) == []
    assert metrics.production_count_by_machine(snapshot) == {"MC-001": 1}


def test_file_with_only_invalid_rows_still_gives_a_report(tmp_path: Path) -> None:
    snapshot = analyze(tmp_path, {"Cycle Time": ""}, {"Temperature": "500"})

    metrics_section = build_results_report(snapshot)["metrics"]

    assert metrics_section == {
        "total_records": 2,
        "average_cycle_time": None,
        "total_defects": 0,
        "production_count_by_machine": {},
        "error_rate_percentage": 100.0,
    }


def test_duplicate_is_found_when_its_timestamp_is_written_differently(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {"Timestamp": "2026-01-01 08:00:00"},
        {"Timestamp": "2026-01-01 08:00:00", "Machine ID": "MC-002"},
        {"Timestamp": "2026-01-01T08:00", "Defect Count": "7"},
    )

    [duplicate] = snapshot.invalid_rows
    assert duplicate.row_number == 3
    [error] = duplicate.errors
    assert (error.field, error.code) == (None, "duplicate_record")
    assert error.raw_value == {"Timestamp": "2026-01-01T08:00", "Machine ID": "MC-001"}
    # The first record is the one that counts.
    assert metrics.production_count_by_machine(snapshot) == {"MC-001": 1, "MC-002": 1}
    assert metrics.total_defects(snapshot) == 0


def test_same_moment_in_another_time_zone_is_a_duplicate(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {"Timestamp": "2026-01-01T08:00:00Z"},
        {"Timestamp": "2026-01-01T10:00:00+02:00"},
    )

    assert found_errors(snapshot) == [(2, None, "duplicate_record")]


def test_only_valid_rows_take_part_in_the_duplicate_check(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {"Temperature": ""},
        {},
        {"Temperature": ""},
    )

    assert found_errors(snapshot) == [
        (1, "Temperature", "missing_value"),
        (3, "Temperature", "missing_value"),
    ]


def test_fields_that_identify_a_duplicate_can_be_configured(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {},
        {"Product ID": "PRD-002"},
        {"Product ID": "PRD-002", "Cycle Time": "20"},
        rules=ValidationRules(duplicate_fields=("Timestamp", "Machine ID", "Product ID")),
    )

    assert found_errors(snapshot) == [(3, None, "duplicate_record")]
    assert snapshot.invalid_rows[0].errors[0].raw_value == {
        "Timestamp": "2026-01-01 08:00:00",
        "Machine ID": "MC-001",
        "Product ID": "PRD-002",
    }


def analyze_text(folder: Path, *lines: str) -> PlantSnapshot:
    """Analyze lines exactly as written, for rows that don't fit the header."""
    source = folder / "production.csv"
    source.write_text("\n".join([",".join(VALID_ROW), *lines]) + "\n", encoding="utf-8")
    with source.open("rb") as file:
        return analyze_file(file, source.name, GENERATED_AT)


def test_row_with_too_few_columns_is_missing_the_rest(tmp_path: Path) -> None:
    snapshot = analyze_text(tmp_path, "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed")

    assert [(e.field, e.code, e.raw_value) for e in snapshot.invalid_rows[0].errors] == [
        ("Defect Count", "missing_value", None),
        ("Temperature", "missing_value", None),
    ]


def test_row_with_too_many_columns_is_not_trusted(tmp_path: Path) -> None:
    # A decimal comma splits one temperature into two values, and the first looks valid.
    snapshot = analyze_text(tmp_path, "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,42,16")

    [error] = snapshot.invalid_rows[0].errors
    assert (error.field, error.code, error.raw_value) == (None, "invalid_format", ["16"])


def test_row_with_too_many_columns_still_has_its_fields_checked(tmp_path: Path) -> None:
    snapshot = analyze_text(tmp_path, "2026-01-01 08:00:00,MC-001,PRD-001,47,72,Completed,0,42.16")

    assert found_errors(snapshot) == [
        (1, "Production Status", "unknown_value"),
        (1, "Defect Count", "invalid_format"),
        (1, None, "invalid_format"),
    ]


def test_trailing_commas_are_harmless(tmp_path: Path) -> None:
    snapshot = analyze_text(tmp_path, "2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0,, ")

    assert found_errors(snapshot) == []


def test_invalid_rows_can_be_filtered_by_error_type(tmp_path: Path) -> None:
    snapshot = analyze(
        tmp_path,
        {"Cycle Time": "", "Temperature": "-1"},
        {"Temperature": "101"},
        {"Timestamp": "2026-01-01 08:01:00"},
        {"Defect Count": "many"},
    )

    def row_numbers(error_code: DataErrorCode | None = None) -> list[int]:
        return [row.row_number for row in metrics.invalid_rows(snapshot, error_code)]

    assert row_numbers() == [1, 2, 4]
    # A row with several errors is found under each of them, and still shows them all.
    assert row_numbers(DataErrorCode.MISSING_VALUE) == [1]
    assert row_numbers(DataErrorCode.OUT_OF_RANGE) == [1, 2]
    assert len(metrics.invalid_rows(snapshot, DataErrorCode.OUT_OF_RANGE)[0].errors) == 2
    assert row_numbers(DataErrorCode.UNKNOWN_VALUE) == []
