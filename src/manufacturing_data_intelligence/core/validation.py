"""Decide whether a source record can be trusted.

It becomes a Cycle Event, or an Invalid Row with its Field Errors.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Self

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

# The key for values that come after the last column of a CSV header.
SURPLUS_VALUES = "(surplus values)"

# The largest whole number that every JSON reader keeps exact. The limit also keeps sums finite.
LARGEST_NUMBER = 2**53 - 1


class ProductionStatus(StrEnum):
    COMPLETED = "Completed"
    REJECTED = "Rejected"
    DOWNTIME = "Downtime"


@dataclass(frozen=True)
class CycleEvent:
    timestamp: datetime
    machine_id: str
    product_id: str
    cycle_time: float
    production_status: ProductionStatus
    defect_count: int
    temperature: float

    @property
    def is_part(self) -> bool:
        """Every cycle that is not Downtime makes exactly one part."""
        return self.production_status is not ProductionStatus.DOWNTIME

    @property
    def is_good_part(self) -> bool:
        return self.production_status is ProductionStatus.COMPLETED and self.defect_count == 0

    @property
    def is_defective_part(self) -> bool:
        return self.is_part and not self.is_good_part


class DataErrorCode(StrEnum):
    MISSING_VALUE = "missing_value"
    INVALID_FORMAT = "invalid_format"
    OUT_OF_RANGE = "out_of_range"
    UNKNOWN_VALUE = "unknown_value"
    DUPLICATE_RECORD = "duplicate_record"


@dataclass(frozen=True)
class FieldError:
    field: str | None
    code: DataErrorCode
    raw_value: Any
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "code": self.code.value,
            "raw_value": self.raw_value,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            field=data["field"],
            code=DataErrorCode(data["code"]),
            raw_value=data["raw_value"],
            message=data["message"],
        )


@dataclass(frozen=True)
class InvalidRow:
    row_number: int
    errors: tuple[FieldError, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "errors": [error.to_dict() for error in self.errors],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            row_number=data["row_number"],
            errors=tuple(FieldError.from_dict(error) for error in data["errors"]),
        )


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
    """Read JSON numbers as text too, so that both formats follow the same rules."""
    raw_value = row[column]
    if raw_value is None:
        return FieldError(column, DataErrorCode.MISSING_VALUE, raw_value, "Must not be empty")
    # Python counts True as the number 1, so it has to be ruled out by name.
    if isinstance(raw_value, bool) or not isinstance(raw_value, str | int | float):
        message = "Must be text or a number"
        return FieldError(column, DataErrorCode.INVALID_FORMAT, raw_value, message)
    text = str(raw_value).strip()
    if not text:
        return FieldError(column, DataErrorCode.MISSING_VALUE, raw_value, "Must not be empty")
    # Loggers that lose power can leave these invisible characters behind.
    if "\0" in text:
        message = "Must not contain NUL characters"
        return FieldError(column, DataErrorCode.INVALID_FORMAT, raw_value, message)
    return text


def _parse_timestamp(row: dict[str, Any], column: str) -> datetime | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    try:
        return _to_timestamp(text)
    except ValueError:
        message = "Must be an ISO 8601 date and time"
        return FieldError(column, DataErrorCode.INVALID_FORMAT, row[column], message)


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
    row: dict[str, Any], column: str, minimum: float, maximum: float = LARGEST_NUMBER
) -> float | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    try:
        number = _to_float(text)
    except ValueError:
        return FieldError(column, DataErrorCode.INVALID_FORMAT, row[column], "Must be a number")
    if number < minimum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be >= {minimum}")
    if number > maximum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be <= {maximum}")
    return number


def _parse_whole_number(row: dict[str, Any], column: str, minimum: int) -> int | FieldError:
    text = _parse_text(row, column)
    if isinstance(text, FieldError):
        return text
    try:
        number = _to_int(text)
    except ValueError:
        message = "Must be a whole number"
        return FieldError(column, DataErrorCode.INVALID_FORMAT, row[column], message)
    if number < minimum:
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], f"Must be >= {minimum}")
    if number > LARGEST_NUMBER:
        message = f"Must be <= {LARGEST_NUMBER}"
        return FieldError(column, DataErrorCode.OUT_OF_RANGE, row[column], message)
    return number


# Python accepts more than we do, so each function below raises ValueError for the rest too.


def _to_timestamp(text: str) -> datetime:
    # Python reads a date alone as midnight, and some timestamps in milliseconds as a date in 1767.
    if "T" not in text and " " not in text:
        raise ValueError(text)
    return datetime.fromisoformat(text)


def _to_float(text: str) -> float:
    _check_plain_number(text)
    number = float(text)
    # One `nan` or `inf` would spoil every sum it is added to.
    if not math.isfinite(number):
        raise ValueError(text)
    return number


def _to_int(text: str) -> int:
    _check_plain_number(text)
    return int(text)


def _check_plain_number(text: str) -> None:
    """Refuse values such as `1_000`, which `int` and `float` accept but other tools don't."""
    if "_" in text or not text.isascii():
        raise ValueError(text)
