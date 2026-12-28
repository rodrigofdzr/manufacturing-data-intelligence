"""What can be wrong with a source record, and how it is reported."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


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


@dataclass(frozen=True)
class InvalidRow:
    row_number: int
    errors: list[FieldError]
