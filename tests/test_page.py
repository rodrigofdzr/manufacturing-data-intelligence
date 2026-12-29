"""The project page must show what the code really does, and must not lose anything unnoticed."""

import json
import re
from typing import Any

import pytest

import build_page

RESULTS = build_page.ROOT / "output" / "results.json"


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    return build_page.page_data()


@pytest.fixture(scope="module")
def page(data: dict[str, Any]) -> str:
    return build_page.render_page(data)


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


def test_code_is_copied_with_its_decorator_and_place() -> None:
    snippet = build_page.code("core/snapshot.py", "Machine.good_parts")
    assert snippet["text"].startswith("@property\ndef good_parts(self) -> int:")
    first_line = int(snippet["place"].rpartition(" ")[2])
    source = (build_page.ROOT / build_page.PACKAGE / "core/snapshot.py").read_text(encoding="utf-8")
    assert source.splitlines()[first_line - 1].strip() == "@property"


def test_code_that_no_longer_exists_stops_the_build() -> None:
    with pytest.raises(LookupError):
        build_page.code("core/snapshot.py", "Machine.renamed")
    with pytest.raises(LookupError):
        build_page.excerpt("core/snapshot.py", "no such line", "class")
    with pytest.raises(LookupError):
        build_page.excerpt("core/snapshot.py", "class Machine", "no such line")


def test_ids_are_unique_and_links_inside_the_page_work(page: str) -> None:
    ids = re.findall(r'\sid="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    targets = re.findall(r'href="#([^"]+)"', page) + re.findall(r"url\(#([^)]+)\)", page)
    assert set(targets) <= set(ids)


def test_diagrams_use_only_the_colors_of_the_page(page: str) -> None:
    # White text stays, because it is always on a strong color.
    assert set(re.findall(r'(?:fill|stroke)="(#\w+)"', page)) == {"#ffffff"}


def _journey(data: dict[str, Any], row_number: int) -> dict[str, Any]:
    [journey] = [found for found in data["journeys"] if found["row_number"] == row_number]
    return dict(journey)
