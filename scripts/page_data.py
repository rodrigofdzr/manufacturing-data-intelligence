"""Collect the facts of the project page. `export_page_data.py` writes them for it.

The page can't fall behind the project: its code is copied from the source files, its figures come
from running the core on the sample, and its diagrams are the ones of the wiki.
"""

import ast
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from statistics import mean
from textwrap import dedent
from typing import Any

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import Machine, PlantSnapshot, ProductOutput
from manufacturing_data_intelligence.core.validation import (
    DEFAULT_RULES,
    CycleEvent,
    duplicate_key,
    parse_cycle_event,
)

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path("src/manufacturing_data_intelligence")
WEB = ROOT / "web"
SAMPLE = ROOT / "data" / "sample_data.csv"
DIAGRAMS = ROOT / "docs" / "wiki" / "images"
REPOSITORY = "https://github.com/rodrigofdzr/manufacturing-data-intelligence"

# The rows that the page follows, one for each thing that can happen to a row.
FOLLOWED_ROWS = {
    1: "Good part",
    81: "Defective part",
    5: "Downtime",
    667: "Impossible temperature",
    2401: "Duplicate",
}

RECORDS_PER_LINE = 125


def page_data() -> dict[str, Any]:
    """Everything on the page that is calculated, and not written in a scene."""
    content = SAMPLE.read_bytes()
    snapshot = _analyze(content)
    return {
        "repository": REPOSITORY,
        "report": build_results_report(snapshot),
        "outcomes": _outcomes(content, snapshot),
        "journeys": [_journey(content, number, name) for number, name in FOLLOWED_ROWS.items()],
        "invalid_rows": [row.to_dict() for row in snapshot.invalid_rows],
        "metrics": _metrics(snapshot),
        "decisions": _decisions(content, snapshot),
        "product_outputs": sum(
            [len(machine.outputs_by_product) for machine in snapshot.machines.values()]
        ),
        "memory": json.loads((WEB / "memory.json").read_text(encoding="utf-8")),
    }


def _analyze(content: bytes) -> PlantSnapshot:
    return analyze_file(BytesIO(content), SAMPLE.name, datetime.now(UTC).replace(microsecond=0))


# Code and diagrams


def code(file: str, name: str) -> dict[str, Any]:
    """Copy a class, function or method, such as `Machine.record_cycle`, from a source file."""
    source = (ROOT / PACKAGE / file).read_text(encoding="utf-8")
    node: Any = ast.parse(source)
    for part in name.split("."):
        named = [child for child in node.body if getattr(child, "name", None) == part]
        if not named:
            raise LookupError(f"{file} has no {name}")
        node = named[0]
    first = min([node.lineno, *[decorator.lineno for decorator in node.decorator_list]])
    return _snippet(file, source, first, node.end_lineno)


def excerpt(file: str, start: str, end: str) -> dict[str, Any]:
    """Copy the lines from the first one with `start` to the next one with `end`."""
    source = (ROOT / PACKAGE / file).read_text(encoding="utf-8")
    lines = source.splitlines()
    first = next((number for number, line in enumerate(lines, 1) if start in line), None)
    if first is None:
        raise LookupError(f"{file} has no line with {start!r}")
    last = next(
        (number for number, line in enumerate(lines, 1) if number >= first and end in line), 0
    )
    if not last:
        raise LookupError(f"{file} has no line with {end!r} after {start!r}")
    return _snippet(file, source, first, last)


def _snippet(file: str, source: str, first: int, last: int) -> dict[str, Any]:
    text = dedent("\n".join(source.splitlines()[first - 1 : last]))
    return {
        "text": text,
        "place": f"{file}, line {first}",
        "url": f"{REPOSITORY}/blob/main/{PACKAGE / file}#L{first}-L{last}",
    }


# The colors of the wiki's diagrams, and the page's own ones that take their place.
DIAGRAM_COLORS = {
    "#08427b": "--diagram-strong",
    "#2a6fb8": "--diagram",
    "#a9cff5": "--diagram-light",
    "#10243c": "--diagram-light-ink",
    "#1b2433": "--ink",
    "#4d5a6e": "--ink-soft",
    "#5b6778": "--ink-soft",
    "#d5dbe5": "--line",
    "#f3f7fc": "--ground",
    "#eef4fb": "--ground",
    "#fafbfd": "--ground",
}


def diagram(name: str) -> str:
    """Take a diagram of the wiki, with the colors of the page."""
    svg = (DIAGRAMS / f"{name}.svg").read_text(encoding="utf-8")
    # Every diagram uses the same short IDs, which have to differ within one page.
    svg = re.sub(r'\bid="(\w+)"', rf'id="{name}-\1"', svg)
    svg = re.sub(r"url\(#(\w+)\)", rf"url(#{name}-\1)", svg)
    svg = svg.replace('aria-labelledby="t d"', f'aria-labelledby="{name}-t {name}-d"')
    for color, variable in DIAGRAM_COLORS.items():
        svg = svg.replace(f'"{color}"', f'"var({variable})"')
    # White boxes get a color of the page. White text stays, as it is always on a strong color.
    svg = re.sub(r'(<rect[^>]*fill=)"#ffffff"', r'\1"var(--sheet)"', svg)
    return svg


# What happens to each row


def _outcomes(content: bytes, snapshot: PlantSnapshot) -> dict[str, Any]:
    """Draw every record of the file as a small square, with one path for each outcome."""
    invalid = {row.row_number for row in snapshot.invalid_rows}
    paths = {"good": "", "defective": "", "downtime": "", "invalid": ""}
    counts = dict.fromkeys(paths, 0)
    for number, row in enumerate(read_rows(BytesIO(content), SAMPLE.name), start=1):
        outcome = "invalid" if number in invalid else _outcome(row)
        line, column = divmod(number - 1, RECORDS_PER_LINE)
        paths[outcome] += f"M{column * 8} {line * 8}h6.5v6.5h-6.5z"
        counts[outcome] += 1
    lines = -(-sum(counts.values()) // RECORDS_PER_LINE)
    return {
        "paths": paths,
        "counts": counts,
        "width": RECORDS_PER_LINE * 8,
        "height": lines * 8,
    }


def _outcome(row: dict[str, Any]) -> str:
    event = parse_cycle_event(row, DEFAULT_RULES)
    if not isinstance(event, CycleEvent):
        raise ValueError(f"An Invalid Row is not in the snapshot: {row}")
    if event.is_good_part:
        return "good"
    return "defective" if event.is_defective_part else "downtime"


def _journey(content: bytes, row_number: int, name: str) -> dict[str, Any]:
    """Follow one row, and compare the snapshot from just before it with the one just after it."""
    lines = content.splitlines(keepends=True)  # Line 0 is the header.
    before = _analyze(b"".join(lines[:row_number]))
    after = _analyze(b"".join(lines[: row_number + 1]))
    [row] = read_rows(BytesIO(lines[0] + lines[row_number]), SAMPLE.name)
    event = parse_cycle_event(row, DEFAULT_RULES)
    journey = {
        "row_number": row_number,
        "name": name,
        "line": lines[row_number].decode("utf-8").strip(),
        "cells": {column: value for column, value in row.items() if isinstance(value, str)},
        "event": None,
        "key": None,
        "invalid_row": None,
        "counts": None,
        "invalid_records": [before.invalid_records, after.invalid_records],
        "valid_records": [before.valid_records, after.valid_records],
    }
    if isinstance(event, CycleEvent):
        journey["event"] = {field: _python_value(value) for field, value in vars(event).items()}
        journey["key"] = [_python_value(value) for value in duplicate_key(event, DEFAULT_RULES)]
    if after.invalid_records > before.invalid_records:
        journey["invalid_row"] = after.invalid_rows[-1].to_dict()
    elif isinstance(event, CycleEvent):
        journey["counts"] = _counts(before, after, event)
    return journey


def _python_value(value: Any) -> str:
    """Write a value as the code would, without the module that `repr` adds to a date."""
    if isinstance(value, datetime):
        return repr(value).removeprefix("datetime.")
    if type(value).__name__ == "ProductionStatus":
        return f"ProductionStatus.{value.name}"
    return repr(value)


def _counts(before: PlantSnapshot, after: PlantSnapshot, event: CycleEvent) -> dict[str, Any]:
    def machine(snapshot: PlantSnapshot) -> Machine:
        return snapshot.machines.get(event.machine_id, Machine(event.machine_id))

    def output(snapshot: PlantSnapshot) -> ProductOutput:
        return machine(snapshot).outputs_by_product.get(event.product_id, ProductOutput())

    def compare(find: Callable[[PlantSnapshot], Any], names: list[str]) -> list[dict[str, Any]]:
        pairs = [
            (name, round(getattr(find(before), name), 2), round(getattr(find(after), name), 2))
            for name in names
        ]
        return [
            {"name": name, "before": old, "after": new, "changed": old != new}
            for name, old, new in pairs
        ]

    return {
        "machine_id": event.machine_id,
        "product_id": event.product_id,
        "machine": compare(machine, ["total_records", "cycle_time_sum", "cycle_time_count"]),
        "output": compare(output, ["good_parts", "defective_parts", "total_defects"]),
    }


# Metrics


def _metrics(snapshot: PlantSnapshot) -> list[dict[str, Any]]:
    """The five required metrics first, then others that need nothing but the same counts."""
    report = build_results_report(snapshot)
    figures = report["metrics"]
    parts = report["parts"]
    machines = report["machines"]
    products = report["products"]
    return [
        {
            "id": "total-records",
            "name": "Total records",
            "required": True,
            "result": f"{figures['total_records']:,}",
            "summary": "Valid records and Invalid Rows together.",
            "formula": "valid records + invalid rows",
            "reads": ["Machine.total_records", "PlantSnapshot.invalid_rows"],
            "code": [
                code("core/snapshot.py", "PlantSnapshot.total_records"),
                code("core/snapshot.py", "PlantSnapshot.valid_records"),
            ],
        },
        {
            "id": "average-cycle-time",
            "name": "Average cycle time",
            "required": True,
            "result": f"{figures['average_cycle_time']:.2f}",
            "summary": "The mean of the valid cycles that are not Downtime. "
            "The source file gives no unit.",
            "formula": "sum of cycle times ÷ number of cycles",
            "reads": ["Machine.cycle_time_sum", "Machine.cycle_time_count"],
            "code": [code("core/metrics.py", "average_cycle_time")],
        },
        {
            "id": "total-defects",
            "name": "Total defects",
            "required": True,
            "result": f"{figures['total_defects']:,}",
            "summary": "Every defect on every valid record. One part can have several.",
            "formula": "defects of every product on every machine, added up",
            "reads": ["ProductOutput.total_defects"],
            "code": [
                code("core/snapshot.py", "PlantSnapshot.total_defects"),
                code("core/snapshot.py", "Machine.total_defects"),
            ],
        },
        {
            "id": "production-count",
            "name": "Production count by machine",
            "required": True,
            "result": f"{parts['good_parts']:,} in total",
            "summary": "Good Parts only: a Completed cycle with no defects.",
            "formula": "good parts of each product, added up for each machine",
            "reads": ["ProductOutput.good_parts"],
            "code": [code("core/metrics.py", "production_count_by_machine")],
            "bars": _bars(figures["production_count_by_machine"]),
        },
        {
            "id": "error-rate",
            "name": "Error rate",
            "required": True,
            "result": f"{figures['error_rate_percentage']:.2f}%",
            "summary": "Records with at least one error, out of all records.",
            "formula": "invalid rows ÷ total records, as a percentage",
            "reads": ["Machine.total_records", "PlantSnapshot.invalid_rows"],
            "code": [code("core/metrics.py", "error_rate_percentage")],
        },
        {
            "id": "parts",
            "name": "Good and defective parts",
            "required": False,
            "result": f"{parts['total_parts']:,} parts",
            "summary": "Every cycle that is not Downtime makes one part, either good or defective.",
            "formula": "good parts + defective parts",
            "reads": ["ProductOutput.good_parts", "ProductOutput.defective_parts"],
            "code": [
                code("core/metrics.py", "total_parts"),
                code("core/metrics.py", "defective_parts"),
            ],
            "bars": _bars({"Good": parts["good_parts"], "Defective": parts["defective_parts"]}),
        },
        {
            "id": "cycle-time-by-machine",
            "name": "Average cycle time by machine",
            "required": False,
            "result": f"{len(machines)} machines",
            "summary": "The same function as for the whole plant, called with a machine's ID.",
            "formula": "sum of a machine's cycle times ÷ its number of cycles",
            "reads": ["Machine.cycle_time_sum", "Machine.cycle_time_count"],
            "code": [code("core/report.py", "machine_totals_section")],
            "bars": _bars({name: row["average_cycle_time"] for name, row in machines.items()}),
        },
        {
            "id": "production-by-product",
            "name": "Production by product",
            "required": False,
            "result": f"{len(products)} products",
            "summary": "The machines' counts, grouped the other way. "
            "No product total is saved, so the two views can't disagree.",
            "formula": "good parts of a product, added up over every machine",
            "reads": ["ProductOutput.good_parts", "ProductOutput.defective_parts"],
            "code": [code("core/metrics.py", "outputs_by_product")],
            "bars": _bars({name: row["good_parts"] for name, row in products.items()}),
        },
        {
            "id": "product-share",
            "name": "Share of each product on a machine",
            "required": False,
            "result": f"{len(machines)} machines, {len(products)} products each",
            "summary": "How much of a machine's Good Parts each product is. "
            "A line adds up to 100%, apart from rounding.",
            "formula": "good parts of one product ÷ all good parts of the machine",
            "reads": ["ProductOutput.good_parts"],
            "code": [code("core/report.py", "_share_percentage")],
            "table": {
                "columns": list(products),
                "rows": {
                    name: [
                        f"{row['products'][product]['share_percentage']:.1f}%"
                        if product in row["products"]
                        else "0.0%"
                        for product in products
                    ]
                    for name, row in machines.items()
                },
            },
        },
        {
            "id": "errors-by-type",
            "name": "Errors by type",
            "required": False,
            "result": f"{sum(report['data_quality']['errors_by_code'].values())} errors",
            "summary": "Every type starts at zero, so a type without errors is still listed.",
            "formula": "errors of each type, counted over the invalid rows",
            "reads": ["PlantSnapshot.invalid_rows"],
            "code": [code("core/snapshot.py", "PlantSnapshot.errors_by_code")],
            "bars": _bars(
                {
                    str(name): count
                    for name, count in report["data_quality"]["errors_by_code"].items()
                }
            ),
        },
    ]


def _decisions(content: bytes, snapshot: PlantSnapshot) -> list[dict[str, Any]]:
    """The choices that change a figure, with the figure that another reading would give."""
    rows = list(read_rows(BytesIO(content), SAMPLE.name))
    invalid = {row.row_number for row in snapshot.invalid_rows}
    valid_rows = [row for number, row in enumerate(rows, start=1) if number not in invalid]
    average = metrics.average_cycle_time(snapshot)
    averages = [metrics.average_cycle_time(snapshot, name) or 0 for name in snapshot.machines]
    downtime = [row for row in valid_rows if row["Production Status"] == "Downtime"]
    return [
        {
            "choice": "Leave downtime out of the average cycle time",
            "metric": "Average cycle time",
            "ours": f"{average:.2f}",
            "other": f"{mean([float(row['Cycle Time']) for row in valid_rows]):.2f}",
            "why": f"No part is made during downtime. Its {len(downtime)} records have a cycle "
            "time of 0, which would lower the average.",
            "reads": [
                "Machine.total_records",
                "Machine.cycle_time_sum",
                "Machine.cycle_time_count",
            ],
        },
        {
            "choice": "Average the cycles, not the machines",
            "metric": "Average cycle time",
            "ours": f"{average:.2f}",
            "other": f"{mean(averages):.2f}",
            "why": "Machines run different numbers of cycles. Saving a sum and a count keeps the "
            "right average possible.",
            "reads": ["Machine.cycle_time_sum", "Machine.cycle_time_count"],
        },
        {
            "choice": "Count only good parts as production",
            "metric": "Production count",
            "ours": f"{metrics.good_parts(snapshot):,}",
            "other": f"{metrics.total_parts(snapshot):,}",
            "why": "A defective part is not production. The report shows both, for readers who "
            "expect the wider meaning.",
            "reads": ["ProductOutput.good_parts", "ProductOutput.defective_parts"],
        },
        {
            "choice": "Leave out the whole row when one field is wrong",
            "metric": "Total defects",
            "ours": f"{snapshot.total_defects:,}",
            "other": f"{sum([int(row['Defect Count']) for row in rows]):,}",
            "why": "Every figure then covers the same records. Counting all rows would add two "
            "defect counts of -1 and one of 1.",
            "reads": ["ProductOutput.total_defects", "PlantSnapshot.invalid_rows"],
        },
    ]


def _bars(values: dict[str, float]) -> list[dict[str, Any]]:
    largest = max(values.values())
    return [
        {
            "label": label,
            "text": f"{value:.2f}" if isinstance(value, float) else f"{value:,}",
            "width": round(value / largest * 100, 1),
        }
        for label, value in values.items()
    ]
