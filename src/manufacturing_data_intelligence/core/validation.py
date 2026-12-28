"""Decide whether a raw row can be trusted."""

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from manufacturing_data_intelligence.core.data_errors import DataErrorCode, FieldError
from manufacturing_data_intelligence.core.events import CycleEvent, ProductionStatus
from manufacturing_data_intelligence.core.readers import SURPLUS_VALUES

# The required columns, and the Cycle Event field each one fills.
EVENT_FIELD_BY_COLUMN = {
    "Timestamp": "timestamp",
    "Machine ID": "machine_id",
    "Product ID": "product_id",
    "Cycle Time": "cycle_time",
    "Production Status": "production_status",
    "Defect Count": "defect_count",
    "Temperature": "temperature",
}


@dataclass(frozen=True)
class ValidationRules:
    """What counts as valid. Processes differ, so everything here can be changed."""

    min_cycle_time: float = 0
    min_defect_count: int = 0
    min_temperature: float = 0
    max_temperature: float = 100
    duplicate_fields: tuple[str, ...] = ("Timestamp", "Machine ID")


DEFAULT_RULES = ValidationRules()


def parse_cycle_event(row: dict[str, Any], rules: ValidationRules) -> CycleEvent | list[FieldError]:
    """Check every field, so that a row shows all its problems at once."""
    parsed: dict[str, Any] = {
        "timestamp": _parse_timestamp(row, "Timestamp"),
        "machine_id": _parse_text(row, "Machine ID"),
        "product_id": _parse_text(row, "Product ID"),
        "cycle_time": _parse_number(row, "Cycle Time", rules.min_cycle_time),
        "production_status": _parse_status(row, "Production Status"),
        "defect_count": _parse_whole_number(row, "Defect Count", rules.min_defect_count),
        "temperature": _parse_number(
            row, "Temperature", rules.min_temperature, rules.max_temperature
        ),
    }
    errors = [value for value in parsed.values() if isinstance(value, FieldError)]
    errors += _check_surplus(row)
    return errors or CycleEvent(**parsed)


def _check_surplus(row: dict[str, Any]) -> list[FieldError]:
    """Distrust a row that is longer than the header, because its values may have shifted.

    A decimal comma does this: `42,16` becomes a believable 42 and a leftover 16.
    Trailing commas are harmless, so blank leftovers are ignored.
    """
    surplus = row.get(SURPLUS_VALUES, [])
    if not any(value.strip() for value in surplus):
        return []
    message = "More values than the header has columns"
    return [FieldError(None, DataErrorCode.INVALID_FORMAT, surplus, message)]


def duplicate_key(event: CycleEvent, rules: ValidationRules) -> tuple[Any, ...]:
    """Use parsed values, so that two ways of writing the same timestamp still match."""
    return tuple(getattr(event, EVENT_FIELD_BY_COLUMN[column]) for column in rules.duplicate_fields)


def duplicate_error(row: dict[str, Any], rules: ValidationRules) -> FieldError:
    """No single field is wrong here, so show all the ones that match an earlier record."""
    return FieldError(
        field=None,
        code=DataErrorCode.DUPLICATE_RECORD,
        raw_value={column: row[column] for column in rules.duplicate_fields},
        message="Duplicate of an earlier valid record",
    )


# Each function below returns the value, or the first problem it finds.


def _parse_text(row: dict[str, Any], column: str) -> str | FieldError:
    raw_value = row[column]
    text: str = (raw_value or "").strip()
    if not text:
        return FieldError(column, DataErrorCode.MISSING_VALUE, raw_value, "Must not be empty")
    return text


def _parse_timestamp(row: dict[str, Any], column: str) -> datetime | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    error = FieldError(
        column, DataErrorCode.INVALID_FORMAT, row[column], "Must be an ISO 8601 date and time"
    )
    # Python reads a date without a time as midnight, which would be a guess.
    if len(text) <= len("2026-01-01"):
        return error
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return error


def _parse_status(row: dict[str, Any], column: str) -> ProductionStatus | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    try:
        return ProductionStatus(text)
    except ValueError:
        message = f"Must be one of: {', '.join(ProductionStatus)}"
        return FieldError(column, DataErrorCode.UNKNOWN_VALUE, row[column], message)


def _parse_number(
    row: dict[str, Any], column: str, minimum: float, maximum: float = math.inf
) -> float | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    error = FieldError(column, DataErrorCode.INVALID_FORMAT, row[column], "Must be a number")
    if _only_python_reads_as_number(text):
        return error
    try:
        number = float(text)
    except ValueError:
        return error
    # Python accepts `nan` and `inf`, but one of them would spoil every sum it is added to.
    if not math.isfinite(number):
        return error
    if number < minimum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be >= {minimum}")
    if number > maximum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be <= {maximum}")
    return number


def _parse_whole_number(row: dict[str, Any], column: str, minimum: int) -> int | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    error = FieldError(column, DataErrorCode.INVALID_FORMAT, row[column], "Must be a whole number")
    if _only_python_reads_as_number(text):
        return error
    try:
        number = int(text)
    except ValueError:
        return error
    if number < minimum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be >= {minimum}")
    return number


def _only_python_reads_as_number(text: str) -> bool:
    """Spot values such as `1_000`, which `int` and `float` accept but other tools don't."""
    return "_" in text or not text.isascii()
