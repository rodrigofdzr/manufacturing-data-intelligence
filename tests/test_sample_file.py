"""The sample file, checked against figures worked out separately from this code."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.json_files import write_json
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

PROJECT = Path(__file__).parent.parent
SAMPLE_FILE = PROJECT / "data" / "sample_data.csv"
SAVED_RESULTS = PROJECT / "output"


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


def test_each_machine_has_the_expected_totals(snapshot: PlantSnapshot) -> None:
    machines = build_results_report(snapshot)["machines"]

    # Total, good and defective parts, total defects and average cycle time.
    assert [
        (machine_id, *list(machine.values())[:5]) for machine_id, machine in machines.items()
    ] == [
        ("MC-001", 288, 259, 29, 45, 51.87),
        ("MC-002", 300, 271, 29, 56, 54.28),
        ("MC-003", 291, 262, 29, 50, 57.09),
        ("MC-004", 292, 265, 27, 47, 58.89),
        ("MC-005", 297, 266, 31, 52, 61.58),
        ("MC-006", 297, 257, 40, 59, 64.63),
        ("MC-007", 304, 279, 25, 40, 67.12),
        ("MC-008", 300, 277, 23, 33, 69.32),
    ]


def test_each_product_has_the_expected_totals(snapshot: PlantSnapshot) -> None:
    products = build_results_report(snapshot)["products"]

    # Total, good and defective parts, and total defects.
    assert [
        (product_id, *list(product.values())[:4]) for product_id, product in products.items()
    ] == [
        ("PRD-001", 472, 429, 43, 70),
        ("PRD-002", 481, 434, 47, 71),
        ("PRD-003", 473, 428, 45, 81),
        ("PRD-004", 474, 426, 48, 78),
        ("PRD-005", 469, 419, 50, 82),
    ]


def test_each_pair_has_the_expected_good_and_defective_parts(snapshot: PlantSnapshot) -> None:
    machines = metrics.machine_to_product_distribution(snapshot)
    products = metrics.product_to_machine_distribution(snapshot)

    # One column for each Product, from PRD-001 to PRD-005.
    expected = {
        "MC-001": [(51, 5), (52, 7), (50, 9), (54, 5), (52, 3)],
        "MC-002": [(53, 8), (59, 1), (58, 4), (52, 6), (49, 10)],
        "MC-003": [(50, 6), (54, 5), (52, 4), (52, 8), (54, 6)],
        "MC-004": [(51, 8), (54, 6), (57, 3), (52, 5), (51, 5)],
        "MC-005": [(53, 6), (54, 6), (49, 9), (55, 6), (55, 4)],
        "MC-006": [(54, 5), (49, 12), (50, 8), (51, 8), (53, 7)],
        "MC-007": [(56, 4), (57, 5), (57, 4), (55, 6), (54, 6)],
        "MC-008": [(61, 1), (55, 5), (55, 4), (55, 4), (51, 9)],
    }
    assert {
        machine_id: [(share.good_parts, share.defective_parts) for share in shares.values()]
        for machine_id, shares in machines.items()
    } == expected
    assert {
        machine_id: [
            (shares[machine_id].good_parts, shares[machine_id].defective_parts)
            for shares in products.values()
        ]
        for machine_id in expected
    } == expected


def test_shares_are_rounded_only_in_the_report(snapshot: PlantSnapshot) -> None:
    report = build_results_report(snapshot)
    share_of_machine = metrics.machine_to_product_distribution(snapshot)["MC-008"]["PRD-001"]
    share_of_product = metrics.product_to_machine_distribution(snapshot)["PRD-001"]["MC-008"]

    # 61 of the 277 Good Parts of MC-008, and of the 429 Good Parts of PRD-001.
    assert share_of_machine.share_percentage == pytest.approx(22.0216606, abs=1e-6)
    assert share_of_product.share_percentage == pytest.approx(14.2191142, abs=1e-6)
    assert report["machines"]["MC-008"]["products"]["PRD-001"]["share_percentage"] == 22.02
    assert report["products"]["PRD-001"]["machines"]["MC-008"]["share_percentage"] == 14.22


def test_totals_by_machine_and_by_product_agree_with_the_plant(snapshot: PlantSnapshot) -> None:
    report = build_results_report(snapshot)
    plant = report["parts"] | {"total_defects": report["metrics"]["total_defects"]}

    for section in ("machines", "products"):
        for figure, plant_total in plant.items():
            assert sum(entry[figure] for entry in report[section].values()) == plant_total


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


def test_saved_results_are_up_to_date(tmp_path: Path) -> None:
    """Analyze the file again as of the saved time, so that everything else has to match exactly."""
    saved_snapshot = json.loads((SAVED_RESULTS / "snapshot.json").read_text(encoding="utf-8"))
    generated_at = datetime.fromisoformat(saved_snapshot["metadata"]["generated_at"])
    with SAMPLE_FILE.open("rb") as file:
        snapshot = analyze_file(file, SAMPLE_FILE.name, generated_at)
    write_json(tmp_path / "snapshot.json", snapshot.to_dict())
    write_json(tmp_path / "results.json", build_results_report(snapshot))

    for name in ("snapshot.json", "results.json"):
        saved = (SAVED_RESULTS / name).read_text(encoding="utf-8")
        assert saved == (tmp_path / name).read_text(encoding="utf-8"), (
            f"output/{name} is out of date. Run: uv run mdi analyze data/sample_data.csv"
        )
