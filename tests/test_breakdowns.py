"""How production is spread across Machines, Products and each pair of the two."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.report import machines_section, products_section
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

# Machines and products are deliberately out of order. MC-003 and PRD-003 have no Good Parts.
SOURCE = """\
Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature
2026-01-01 08:00:00,MC-003,PRD-003,50.0,Rejected,0,40.0
2026-01-01 08:01:00,MC-002,PRD-002,10.0,Completed,0,40.0
2026-01-01 08:02:00,MC-002,PRD-001,20.0,Rejected,1,40.0
2026-01-01 08:03:00,MC-002,PRD-001,99.0,Downtime,1,40.0
2026-01-01 08:04:00,MC-001,PRD-002,10.0,Completed,0,40.0
2026-01-01 08:05:00,MC-001,PRD-001,10.0,Completed,0,40.0
2026-01-01 08:06:00,MC-001,PRD-001,10.0,Completed,0,40.0
2026-01-01 08:07:00,MC-001,PRD-001,30.0,Completed,2,40.0
2026-01-01 08:08:00,MC-001,PRD-001,15.0,Completed,0,40.0
2026-01-01 08:09:00,MC-004,PRD-001,99.0,Downtime,0,40.0
"""


@pytest.fixture
def snapshot(tmp_path: Path) -> PlantSnapshot:
    source = tmp_path / "production.csv"
    source.write_text(SOURCE, encoding="utf-8")
    with source.open("rb") as file:
        return analyze_file(file, source.name, datetime(2026, 1, 1, 12, 0, tzinfo=UTC))


def parts_and_defects(section: dict[str, Any]) -> list[tuple[Any, ...]]:
    """A list, not a dict, so that comparing it also checks the order."""
    names = ("total_parts", "good_parts", "defective_parts", "total_defects")
    return [(key, *(figures[name] for name in names)) for key, figures in section.items()]


def shares(section: dict[str, Any], others: str) -> dict[str, dict[str, tuple[Any, ...]]]:
    names = ("good_parts", "defective_parts", "share_percentage")
    return {
        key: {
            other: tuple(share[name] for name in names) for other, share in figures[others].items()
        }
        for key, figures in section.items()
    }


def test_parts_and_defects_by_machine(snapshot: PlantSnapshot) -> None:
    assert parts_and_defects(machines_section(snapshot)) == [
        ("MC-001", 5, 4, 1, 2),
        ("MC-002", 2, 1, 1, 2),
        ("MC-003", 1, 0, 1, 0),
        ("MC-004", 0, 0, 0, 0),
    ]


def test_parts_and_defects_by_product(snapshot: PlantSnapshot) -> None:
    assert parts_and_defects(products_section(snapshot)) == [
        ("PRD-001", 5, 3, 2, 4),
        ("PRD-002", 2, 2, 0, 0),
        ("PRD-003", 1, 0, 1, 0),
    ]


def test_average_cycle_time_of_one_machine_leaves_out_its_downtime(snapshot: PlantSnapshot) -> None:
    assert metrics.average_cycle_time(snapshot, "MC-001") == 15.0
    assert metrics.average_cycle_time(snapshot, "MC-002") == 15.0
    assert metrics.average_cycle_time(snapshot, "MC-004") is None


def test_average_cycle_time_of_an_unknown_machine_is_an_error(snapshot: PlantSnapshot) -> None:
    # None would look like a machine that was always in Downtime.
    with pytest.raises(KeyError):
        metrics.average_cycle_time(snapshot, "MC-999")


def test_each_machine_lists_its_products_with_their_share_of_good_parts(
    snapshot: PlantSnapshot,
) -> None:
    distribution = shares(machines_section(snapshot), "products")

    assert list(distribution) == ["MC-001", "MC-002", "MC-003", "MC-004"]
    assert list(distribution["MC-001"].items()) == [
        ("PRD-001", (3, 1, 75.0)),
        ("PRD-002", (1, 0, 25.0)),
    ]
    assert list(distribution["MC-002"].items()) == [
        ("PRD-001", (0, 1, 0.0)),
        ("PRD-002", (1, 0, 100.0)),
    ]


def test_shares_are_zero_when_a_machine_has_no_good_parts(snapshot: PlantSnapshot) -> None:
    distribution = shares(machines_section(snapshot), "products")

    assert distribution["MC-003"] == {"PRD-003": (0, 1, 0.0)}
    assert distribution["MC-004"] == {"PRD-001": (0, 0, 0.0)}


def test_each_product_lists_its_machines_with_their_share_of_good_parts(
    snapshot: PlantSnapshot,
) -> None:
    distribution = shares(products_section(snapshot), "machines")

    assert list(distribution) == ["PRD-001", "PRD-002", "PRD-003"]
    assert list(distribution["PRD-001"].items()) == [
        ("MC-001", (3, 1, 100.0)),
        ("MC-002", (0, 1, 0.0)),
        ("MC-004", (0, 0, 0.0)),
    ]
    assert list(distribution["PRD-002"].items()) == [
        ("MC-001", (1, 0, 50.0)),
        ("MC-002", (1, 0, 50.0)),
    ]
    assert distribution["PRD-003"] == {"MC-003": (0, 1, 0.0)}
