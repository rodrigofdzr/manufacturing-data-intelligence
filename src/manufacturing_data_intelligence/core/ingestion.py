"""Turn a source file into a Plant Snapshot."""

from datetime import datetime
from typing import BinaryIO

from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from manufacturing_data_intelligence.core.validation import (
    DEFAULT_RULES,
    CycleEvent,
    InvalidRow,
    ValidationRules,
    duplicate_error,
    duplicate_key,
    parse_cycle_event,
)


class TooManyErrorsError(Exception):
    """The file has more Field Errors than the caller allows. Separate, because the limit is theirs.

    Every error is kept to be reported, so without a limit a small file can fill the memory.
    """

    def __init__(self, max_field_errors: int) -> None:
        super().__init__(
            f"The file has more than {max_field_errors:,} errors, so it was not analyzed. "
            "Check that its columns and values have the right format."
        )


class TooManyPairsError(Exception):
    """The file has more Machine and Product pairs than the caller allows.

    Every pair has its own counts, so a file where each row is a new pair can fill the memory too.
    """

    def __init__(self, max_pairs: int) -> None:
        super().__init__(
            f"The file has more than {max_pairs:,} different pairs of Machine and Product, "
            "so it was not analyzed. "
            "Check that the Machine ID and Product ID columns hold the right values."
        )


def analyze_file(
    file: BinaryIO,
    file_name: str,
    generated_at: datetime,
    rules: ValidationRules = DEFAULT_RULES,
    max_field_errors: int | None = None,
    max_pairs: int | None = None,
) -> PlantSnapshot:
    """Take an open file, not a path, so that an upload doesn't have to be saved first.

    With a maximum number of errors, or of Machine and Product pairs, stop as soon as the file has
    more than that, with TooManyErrorsError or TooManyPairsError.
    """
    snapshot = PlantSnapshot(BatchMetadata(file_name, generated_at))
    seen_keys = set()
    pairs = set()
    field_errors = 0
    for row_number, row in enumerate(read_rows(file, file_name), start=1):
        event_or_errors = parse_cycle_event(row, rules)
        if isinstance(event_or_errors, CycleEvent):
            event = event_or_errors
            key = duplicate_key(event, rules)
            if key not in seen_keys:
                seen_keys.add(key)
                snapshot.record_cycle(event)
                pairs.add((event.machine_id, event.product_id))
                if max_pairs is not None and len(pairs) > max_pairs:
                    raise TooManyPairsError(max_pairs)
                continue
            errors = [duplicate_error(row, rules)]
        else:
            errors = event_or_errors

        snapshot.record_invalid_row(InvalidRow(row_number, tuple(errors)))
        field_errors += len(errors)
        if max_field_errors is not None and field_errors > max_field_errors:
            raise TooManyErrorsError(max_field_errors)
    return snapshot
