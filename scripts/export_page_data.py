"""Write everything that the page in `web` shows into one JSON file.

The figures, code and diagrams come from `page_data`. The frames are the Plant Snapshot as it was
after a number of rows.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from enum import Enum
from io import BytesIO
from typing import Any, get_args, get_type_hints

from fastapi.testclient import TestClient

from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.storage import InMemorySnapshotStore
from manufacturing_data_intelligence.core import report
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.snapshot import Machine, PlantSnapshot, ProductOutput
from manufacturing_data_intelligence.core.validation import CycleEvent, FieldError, InvalidRow
from page_data import FOLLOWED_ROWS, ROOT, SAMPLE, WEB, code, diagram, excerpt, page_data

OUTPUT = WEB / "src" / "data" / "page.json"
MODEL = [CycleEvent, PlantSnapshot, Machine, ProductOutput, InvalidRow, FieldError]
ROWS_PER_FRAME = 50
LINES_ON_FIRST_SLIDE = 16
# The page shows these one by one, because they bring the machines and the products.
FIRST_ROWS = 40
SECONDS_PER_BAR = 2

# The addresses that a visitor can try, the core function behind each, and the counts it reads.
OUTPUT_COUNTS = ["good_parts", "defective_parts"]
API_ADDRESSES: list[tuple[str, str, Callable[..., Any], list[str]]] = [
    (
        "How many parts?",
        "/parts/sample",
        report.parts_section,
        [f"*/products/{count}" for count in OUTPUT_COUNTS],
    ),
    (
        "What did MC-001 make?",
        "/machines/sample/MC-001",
        report.machines_section,
        ["MC-001/*"],
    ),
    (
        "Who makes PRD-001?",
        "/products/sample/PRD-001/machines",
        report.products_section,
        [f"*/PRD-001/{count}" for count in OUTPUT_COUNTS],
    ),
    (
        "PRD-001 on MC-001?",
        "/machines/sample/MC-001/products/PRD-001",
        report.product_on_machine_section,
        ["MC-001/PRD-001"],
    ),
    (
        "Can I trust the file?",
        "/audit/summary/sample",
        report.audit_section,
        ["valid", "invalid"],
    ),
]
LONGEST_JSON_LINE = 84


def main() -> None:
    snippets = {
        "readRow": excerpt("core/readers.py", "for cells in reader:", "yield row"),
        "frozenEvent": excerpt(
            "core/validation.py", "@dataclass(frozen=True)", "temperature: float"
        ),
        "parseRow": code("core/validation.py", "parse_cycle_event"),
        "snapshotStore": excerpt(
            "api/storage.py",
            "def save(self, analysis_id: UUID",
            "def find(self, analysis_id: UUID)",
        ),
        "rowLoop": excerpt(
            "core/ingestion.py", "in enumerate(read_rows(", "in enumerate(read_rows("
        ),
        "readParts": excerpt("api/analyses.py", "def read_parts(", "return parts_section"),
        "errorRate": code("core/metrics.py", "error_rate_percentage"),
        # The page only links to these.
        "duplicateKey": code("core/validation.py", "duplicate_key"),
        "seenKeys": excerpt("core/ingestion.py", "if key not in seen_keys", "seen_keys.add(key)"),
        "machineRecordCycle": code("core/snapshot.py", "Machine.record_cycle"),
        "recordInvalidRow": code("core/snapshot.py", "PlantSnapshot.record_invalid_row"),
    }
    diagrams = {name: diagram(name) for name in ("deployment",)}

    page = page_data()
    data = {
        **page,
        "snippets": snippets,
        "diagrams": diagrams,
        "frames": _frames(),
        **_choice_pictures(page["invalid_rows"]),
        "classes": {kind.__name__: _field_types(kind) for kind in MODEL},
        "glossary": _glossary(),
        "api_answers": _api_answers(),
        "source_file": {
            "name": SAMPLE.name,
            "lines": SAMPLE.read_text(encoding="utf-8").splitlines()[:LINES_ON_FIRST_SLIDE],
        },
    }
    # JavaScript would show 0.0 as 0, so decimal numbers are written as text.
    data = json.loads(json.dumps(data), parse_float=str)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUTPUT}")


def _glossary() -> dict[str, str]:
    """Each term of the project's glossary, with its meaning."""
    text = (ROOT / "GLOSSARY.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^\*\*(.+?)\*\*:\n(.+)$", text, flags=re.MULTILINE))


def _api_answers() -> list[dict[str, Any]]:
    """Ask the real API for the sample, so that the page shows its real answers."""
    client = TestClient(create_app(Settings(), InMemorySnapshotStore()))
    answers = []
    for question, address, function, reads in API_ADDRESSES:
        response = client.get(f"/api/v1{address}")
        response.raise_for_status()
        answers.append(
            {
                "question": question,
                "address": f"/api/v1{address}",
                "function": function.__name__,
                "reads": reads,
                "text": _short_json(response.json()),
            }
        )
    return answers


def _short_json(value: Any, indent: str = "") -> str:
    """Like `json.dumps`, but an object that fits on one line stays on it."""
    one_line = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, dict) or (indent and len(indent + one_line) <= LONGEST_JSON_LINE):
        return one_line
    inner = indent + "  "
    lines = [f"{inner}{json.dumps(key)}: {_short_json(item, inner)}" for key, item in value.items()]
    return "{\n" + ",\n".join(lines) + f"\n{indent}}}"


def _field_types(kind: type) -> dict[str, str]:
    """The type of each field of a class. `enum` stands for the name of one of the project's own."""
    return {name: _type_name(hint) for name, hint in get_type_hints(kind).items()}


def _type_name(hint: Any) -> str:
    if isinstance(hint, type):
        return "enum" if issubclass(hint, Enum) else hint.__name__
    # `str | None` is a str that can be left out.
    kinds = [_type_name(kind) for kind in get_args(hint) if kind is not type(None)]
    return kinds[0] if len(kinds) == 1 else str(hint)


def _choice_pictures(invalid_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """How many valid records of the sample have each cycle time."""
    rows = dict(enumerate(read_rows(BytesIO(SAMPLE.read_bytes()), SAMPLE.name), start=1))
    for row in invalid_rows:
        del rows[row["row_number"]]
    bars = Counter(int(float(row["Cycle Time"]) // SECONDS_PER_BAR) for row in rows.values())
    return {
        "cycle_times": [
            {"from": bar * SECONDS_PER_BAR, "to": (bar + 1) * SECONDS_PER_BAR, "records": records}
            for bar, records in sorted(bars.items())
        ],
    }


def _frames() -> dict[int, Any]:
    """Run the core on the start of the sample, up to every row that the page stops at."""
    lines = SAMPLE.read_bytes().splitlines(keepends=True)  # Line 0 is the header.
    stops = {*range(FIRST_ROWS + 1), *range(0, len(lines), ROWS_PER_FRAME), len(lines) - 1}
    for row_number in FOLLOWED_ROWS:
        stops |= {row_number - 1, row_number}
    return {rows: _frame(b"".join(lines[: rows + 1])) for rows in sorted(stops)}


def _frame(content: bytes) -> dict[str, Any]:
    snapshot = analyze_file(BytesIO(content), SAMPLE.name, datetime.now(UTC))
    return {
        "valid": snapshot.valid_records,
        "invalid": snapshot.invalid_records,
        "machines": {
            machine_id: {
                "total_records": machine.total_records,
                "cycle_time_sum": f"{machine.cycle_time_sum:.2f}",
                "cycle_time_count": machine.cycle_time_count,
                "products": {
                    product_id: [output.good_parts, output.defective_parts, output.total_defects]
                    for product_id, output in machine.outputs_by_product.items()
                },
            }
            for machine_id, machine in snapshot.machines.items()
        },
    }


if __name__ == "__main__":
    main()
