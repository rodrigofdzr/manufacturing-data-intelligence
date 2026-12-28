"""Turn a source file into a Plant Snapshot."""

from datetime import datetime
from typing import BinaryIO

from manufacturing_data_intelligence.core.data_errors import InvalidRow
from manufacturing_data_intelligence.core.events import CycleEvent
from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from manufacturing_data_intelligence.core.validation import (
    DEFAULT_RULES,
    ValidationRules,
    duplicate_error,
    duplicate_key,
    parse_cycle_event,
)


def analyze_file(
    file: BinaryIO,
    file_name: str,
    generated_at: datetime,
    rules: ValidationRules = DEFAULT_RULES,
) -> PlantSnapshot:
    """Take an open file, not a path, so that an upload doesn't have to be saved first."""
    snapshot = PlantSnapshot(BatchMetadata(file_name, generated_at))
    seen_keys = set()
    for row_number, row in enumerate(read_rows(file, file_name), start=1):
        result = parse_cycle_event(row, rules)
        if not isinstance(result, CycleEvent):
            snapshot.record_invalid_row(InvalidRow(row_number, tuple(result)))
            continue
        key = duplicate_key(result, rules)
        if key in seen_keys:
            snapshot.record_invalid_row(InvalidRow(row_number, (duplicate_error(row, rules),)))
            continue
        seen_keys.add(key)
        snapshot.record_cycle(result)
    return snapshot
