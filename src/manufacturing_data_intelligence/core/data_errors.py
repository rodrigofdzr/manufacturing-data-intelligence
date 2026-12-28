"""What can be wrong with a source record, and how it is reported."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self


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
