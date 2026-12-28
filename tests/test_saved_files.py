"""What the saved snapshot, report and files look like to someone reading them."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.json_files import write_json
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot

GENERATED_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
HEADER = "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature"
# Machines and products are deliberately out of order.
ROWS = [
    "2026-01-01 08:00:00,MC-002,PRD-002,10.125,Completed,0,40.0",
    "2026-01-01 08:01:00,MC-002,PRD-001,20.0,Rejected,2,40.0",
    "2026-01-01 08:02:00,MC-001,PRD-001,30.0,Completed,0,40.0",
    "2026-01-01 08:03:00,MC-001,PRD-001,99.0,Downtime,1,40.0",
    "2026-01-01T08:03:00,MC-001,PRD-001,99.0,Downtime,1,40.0",
    "2026-01-01 08:04:00,MC-001,,-5,Completed,0,",
]
EXPECTED_SNAPSHOT = {
    "metadata": {
        "schema_version": "1.0",
        "generated_at": "2026-01-01T12:00:00+00:00",
        "source_file": "production.csv",
    },
    "ingestion_audit": {
        "valid_records": 4,
        "invalid_records": 2,
        "errors_by_code": {
            "missing_value": 2,
            "invalid_format": 0,
            "out_of_range": 1,
            "unknown_value": 0,
            "duplicate_record": 1,
        },
    },
    "machines": {
        "MC-001": {
            "total_records": 2,
            "cycle_time_sum": 30.0,
            "cycle_time_count": 1,
            "outputs_by_product": {
                "PRD-001": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 1,
                },
            },
        },
        "MC-002": {
            "total_records": 2,
            "cycle_time_sum": 30.125,
            "cycle_time_count": 2,
            "outputs_by_product": {
                "PRD-001": {
                    "total_parts": 1,
                    "good_parts": 0,
                    "defective_parts": 1,
                    "total_defects": 2,
                },
                "PRD-002": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 0,
                },
            },
        },
    },
    "invalid_rows": [
        {
            "row_number": 5,
            "errors": [
                {
                    "field": None,
                    "code": "duplicate_record",
                    "raw_value": {"Timestamp": "2026-01-01T08:03:00", "Machine ID": "MC-001"},
                    "message": "Duplicate of an earlier valid record",
                },
            ],
        },
        {
            "row_number": 6,
            "errors": [
                {
                    "field": "Product ID",
                    "code": "missing_value",
                    "raw_value": "",
                    "message": "Must not be empty",
                },
                {
                    "field": "Cycle Time",
                    "code": "out_of_range",
                    "raw_value": "-5",
                    "message": "Must be >= 0",
                },
                {
                    "field": "Temperature",
                    "code": "missing_value",
                    "raw_value": "",
                    "message": "Must not be empty",
                },
            ],
        },
    ],
}


def analyze_rows(folder: Path) -> PlantSnapshot:
    source = folder / "production.csv"
    source.write_text("\n".join([HEADER, *ROWS]) + "\n", encoding="utf-8")
    with source.open("rb") as file:
        return analyze_file(file, source.name, GENERATED_AT)


def test_snapshot_keeps_a_fixed_order_and_full_precision(tmp_path: Path) -> None:
    saved = json.dumps(analyze_rows(tmp_path).to_dict())

    # Comparing text also compares the order of the keys.
    assert saved == json.dumps(EXPECTED_SNAPSHOT)


def test_saved_snapshot_loads_without_losing_anything(tmp_path: Path) -> None:
    snapshot = analyze_rows(tmp_path)

    loaded = PlantSnapshot.from_dict(json.loads(json.dumps(snapshot.to_dict())))

    assert loaded == snapshot


def test_errors_of_an_invalid_row_cannot_be_changed(tmp_path: Path) -> None:
    snapshot = analyze_rows(tmp_path)

    assert all(isinstance(row.errors, tuple) for row in snapshot.invalid_rows)


def test_report_keeps_a_fixed_order_and_rounds_its_figures(tmp_path: Path) -> None:
    report = build_results_report(analyze_rows(tmp_path))

    assert json.dumps(report) == json.dumps(
        {
            "metadata": EXPECTED_SNAPSHOT["metadata"],
            "metrics": {
                "total_records": 6,
                "average_cycle_time": 20.04,  # 60.125 / 3 = 20.041666...
                "total_defects": 3,
                "production_count_by_machine": {"MC-001": 1, "MC-002": 1},
                "error_rate_percentage": 33.33,
            },
            "parts": {"total_parts": 3, "good_parts": 2, "defective_parts": 1},
            "data_quality": EXPECTED_SNAPSHOT["ingestion_audit"],
            "machines": {
                "MC-001": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 1,
                    "average_cycle_time": 30.0,
                    "products": {
                        "PRD-001": {
                            "good_parts": 1,
                            "defective_parts": 0,
                            "share_percentage": 100.0,
                        },
                    },
                },
                "MC-002": {
                    "total_parts": 2,
                    "good_parts": 1,
                    "defective_parts": 1,
                    "total_defects": 2,
                    "average_cycle_time": 15.06,  # 30.125 / 2 = 15.0625
                    "products": {
                        "PRD-001": {
                            "good_parts": 0,
                            "defective_parts": 1,
                            "share_percentage": 0.0,
                        },
                        "PRD-002": {
                            "good_parts": 1,
                            "defective_parts": 0,
                            "share_percentage": 100.0,
                        },
                    },
                },
            },
            "products": {
                "PRD-001": {
                    "total_parts": 2,
                    "good_parts": 1,
                    "defective_parts": 1,
                    "total_defects": 3,
                    "machines": {
                        "MC-001": {
                            "good_parts": 1,
                            "defective_parts": 0,
                            "share_percentage": 100.0,
                        },
                        "MC-002": {
                            "good_parts": 0,
                            "defective_parts": 1,
                            "share_percentage": 0.0,
                        },
                    },
                },
                "PRD-002": {
                    "total_parts": 1,
                    "good_parts": 1,
                    "defective_parts": 0,
                    "total_defects": 0,
                    "machines": {
                        "MC-002": {
                            "good_parts": 1,
                            "defective_parts": 0,
                            "share_percentage": 100.0,
                        },
                    },
                },
            },
        }
    )


def test_report_leaves_average_cycle_time_empty_without_cycles() -> None:
    report = build_results_report(PlantSnapshot(BatchMetadata("empty.csv", GENERATED_AT)))

    assert report["metrics"]["average_cycle_time"] is None


def test_failed_write_keeps_the_previous_file(tmp_path: Path) -> None:
    target = tmp_path / "results.json"
    write_json(target, {"figure": 1})

    with pytest.raises(TypeError):
        write_json(target, {"figure": 2, "unsupported": object()})

    assert json.loads(target.read_text(encoding="utf-8")) == {"figure": 1}
    assert list(tmp_path.iterdir()) == [target]


def test_reader_with_the_old_file_open_never_sees_the_new_one_half_written(
    tmp_path: Path,
) -> None:
    target = tmp_path / "results.json"
    write_json(target, {"figure": 1})

    with target.open(encoding="utf-8") as reader:
        write_json(target, {"figure": 2})
        assert json.load(reader) == {"figure": 1}

    assert json.loads(target.read_text(encoding="utf-8")) == {"figure": 2}
