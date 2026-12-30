"""The project page must show what the code really does, and must not lose anything unnoticed."""

import json
import re
from datetime import datetime
from typing import Any

import pytest

import page_data
from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.validation import (
    DEFAULT_RULES,
    CycleEvent,
    parse_cycle_event,
)

RESULTS = page_data.ROOT / "output" / "results.json"


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    return page_data.page_data()


def test_figures_are_the_published_ones(data: dict[str, Any]) -> None:
    published = json.loads(RESULTS.read_text(encoding="utf-8"))
    for section in ("metrics", "parts", "data_quality", "machines", "products"):
        assert data["report"][section] == published[section]


def test_every_record_is_drawn_once(data: dict[str, Any]) -> None:
    outcomes = data["outcomes"]
    assert outcomes["counts"] == {"good": 2136, "defective": 233, "downtime": 113, "invalid": 18}
    for name, path in outcomes["paths"].items():
        assert path.count("M") == outcomes["counts"][name]


@pytest.mark.parametrize(
    ("row_number", "changes"),
    [
        (1, {"total_records", "cycle_time_sum", "cycle_time_count", "good_parts"}),
        (
            81,
            {
                "total_records",
                "cycle_time_sum",
                "cycle_time_count",
                "defective_parts",
                "total_defects",
            },
        ),
        (5, {"total_records"}),
    ],
)
def test_counted_rows_show_the_counts_they_change(
    data: dict[str, Any], row_number: int, changes: set[str]
) -> None:
    counts = _journey(data, row_number)["counts"]
    changed = {count["name"] for count in counts["machine"] + counts["output"] if count["changed"]}
    assert changed == changes


@pytest.mark.parametrize(
    ("row_number", "code"), [(667, "out_of_range"), (2401, "duplicate_record")]
)
def test_invalid_rows_show_their_error(data: dict[str, Any], row_number: int, code: str) -> None:
    journey = _journey(data, row_number)
    assert journey["counts"] is None
    assert [error["code"] for error in journey["invalid_row"]["errors"]] == [code]


def test_decisions_show_both_readings(data: dict[str, Any]) -> None:
    readings = [(decision["ours"], decision["other"]) for decision in data["decisions"]]
    assert readings == [
        ("60.67", "57.90"),
        ("60.67", "60.60"),
        ("2,136", "2,369"),
        ("382", "381"),
    ]
    assert "Its 113 records" in data["decisions"][0]["why"]


def test_reason_for_leaving_out_whole_rows_is_true(data: dict[str, Any]) -> None:
    lines = page_data.SAMPLE.read_text(encoding="utf-8").splitlines()
    column = lines[0].split(",").index("Defect Count")
    counts = [int(lines[row["row_number"]].split(",")[column]) for row in data["invalid_rows"]]
    assert sorted([count for count in counts if count != 0]) == [-1, -1, 1]


def test_code_is_copied_with_its_decorator_and_place() -> None:
    snippet = page_data.code("core/snapshot.py", "Machine.good_parts")
    assert snippet["text"].startswith("@property\ndef good_parts(self) -> int:")
    first_line = int(snippet["place"].rpartition(" ")[2])
    source = (page_data.ROOT / page_data.PACKAGE / "core/snapshot.py").read_text(encoding="utf-8")
    assert source.splitlines()[first_line - 1].strip() == "@property"


def test_code_that_no_longer_exists_stops_the_build() -> None:
    with pytest.raises(LookupError):
        page_data.code("core/snapshot.py", "Machine.renamed")
    with pytest.raises(LookupError):
        page_data.excerpt("core/snapshot.py", "no such line", "class")
    with pytest.raises(LookupError):
        page_data.excerpt("core/snapshot.py", "class Machine", "no such line")


def test_diagram_uses_only_the_colors_of_the_page() -> None:
    svg = page_data.diagram("deployment")
    # White text stays, because it is always on a strong color.
    assert set(re.findall(r'(?:fill|stroke)="(#\w+)"', svg)) == {"#ffffff"}
    styles = (page_data.WEB / "src/styles/stage.css").read_text(encoding="utf-8")
    # A color without a value would be black.
    assert set(re.findall(r"var\((--[\w-]+)\)", svg)) <= set(re.findall(r"(--[\w-]+):", styles))


def _journey(data: dict[str, Any], row_number: int) -> dict[str, Any]:
    [journey] = [found for found in data["journeys"] if found["row_number"] == row_number]
    return dict(journey)


def test_valid_records_of_the_sample_are_in_time_order() -> None:
    """The page says so, where it explains why the keys are kept anyway."""
    last: dict[str, datetime] = {}
    with page_data.SAMPLE.open("rb") as file:
        events = [
            parse_cycle_event(row, DEFAULT_RULES) for row in read_rows(file, page_data.SAMPLE.name)
        ]
    for event in events:
        if isinstance(event, CycleEvent):
            assert event.timestamp >= last.get(event.machine_id, event.timestamp)
            last[event.machine_id] = event.timestamp
