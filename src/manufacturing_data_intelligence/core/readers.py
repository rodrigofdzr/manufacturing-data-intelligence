"""Turn source files into raw rows, before anything is known about their values.

A row holds the required columns, so extra columns can't affect the figures. A CSV row also holds
any values after the last column, because they show that the row can't be trusted.
Every reader raises UnusableFileError when the file as a whole can't be trusted.
"""

import csv
import io
import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any, BinaryIO

from manufacturing_data_intelligence.core.validation import EVENT_FIELD_BY_COLUMN, SURPLUS_VALUES


class UnusableFileError(Exception):
    """The file can't be analyzed at all, so there are no rows to report on."""


class UnsupportedFileTypeError(Exception):
    """The file is of a type we don't read. Separate, because nothing is wrong with the file."""


# Far more than a record needs, and far less than Python can write back.
MAX_NESTING = 20

EMPTY_FILE = "The file is empty."
NOT_UTF_8 = "The file is not UTF-8 text."
TOO_DEEP = "The file has values that are nested too deeply."
NOT_RECORDS = "The file must be a JSON array of record objects."


def read_rows(file: BinaryIO, file_name: str) -> Iterator[dict[str, Any]]:
    """Pick the reader by the ending of the file name."""
    file_type = Path(file_name).suffix.lower()
    if file_type == ".csv":
        return read_csv(file)
    if file_type == ".json":
        return read_json(file)
    raise UnsupportedFileTypeError("Unsupported file type. Use a .csv or .json file.")


def read_csv(file: BinaryIO) -> Iterator[dict[str, Any]]:
    """Yield one row at a time, so memory doesn't grow with the file.

    Values that a short row lacks are None. A long row keeps the extra ones as a list.
    """
    # Spreadsheet programs start a file with a byte order mark, which `utf-8-sig` removes.
    text = io.TextIOWrapper(file, encoding="utf-8-sig", newline="")
    # Without `strict`, a quote that is never closed would swallow the rows after it.
    reader = csv.reader(text, strict=True)
    last_good_line = 0
    try:
        header = next((cells for cells in reader if any(cell.strip() for cell in cells)), None)
        if header is None:
            raise UnusableFileError(EMPTY_FILE)
        names = [name.strip() for name in header]
        _check_not_repeated(names)
        _check_not_missing(set(names))
        positions = {column: names.index(column) for column in EVENT_FIELD_BY_COLUMN}
        last_good_line = reader.line_num
        for cells in reader:
            last_good_line = reader.line_num
            if not cells:  # A blank line is not a record.
                continue
            row: dict[str, Any] = {
                column: cells[position] if position < len(cells) else None
                for column, position in positions.items()
            }
            row[SURPLUS_VALUES] = cells[len(names) :]
            yield row
    except UnicodeDecodeError as error:
        raise UnusableFileError(NOT_UTF_8) from error
    except csv.Error as error:
        raise UnusableFileError(
            f"The file is not valid CSV from line {last_good_line + 1}. Check for a missing quote."
        ) from error
    finally:
        # Without this, the wrapper would close a file that belongs to the caller.
        text.detach()


def read_json(file: BinaryIO) -> Iterator[dict[str, Any]]:
    """Yield one row at a time. All records together can take forty times the size of the file."""
    text = _read_text(file)
    _check_columns(text)
    for record in _read_records(text):
        row = {column: record.get(column) for column in EVENT_FIELD_BY_COLUMN}
        _check_can_be_saved(row)
        yield row


def _check_columns(text: str) -> None:
    """Read until every column has been seen, which is usually in the first record.

    One record without a column is an Invalid Row. The column is only missing if no record has it.
    """
    missing = set(EVENT_FIELD_BY_COLUMN)
    record = None
    for record in _read_records(text):
        missing -= record.keys()
        if not missing:
            return
    if record is not None:
        _check_not_missing(EVENT_FIELD_BY_COLUMN.keys() - missing)


def _read_text(file: BinaryIO) -> str:
    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise UnusableFileError(NOT_UTF_8) from error
    if not text.strip():
        raise UnusableFileError(EMPTY_FILE)
    return text


def _read_records(text: str) -> Iterator[dict[str, Any]]:
    """Yield the records with their names trimmed, and explain what is wrong with the file."""
    try:
        for record in _read_array(text):
            if not isinstance(record, dict):
                raise UnusableFileError(NOT_RECORDS)
            yield {name.strip(): value for name, value in record.items()}
    except json.JSONDecodeError as error:
        position = f"line {error.lineno}, column {error.colno}"
        raise UnusableFileError(f"The file is not valid JSON ({position}).") from error
    except RecursionError as error:
        raise UnusableFileError(TOO_DEEP) from error


def _read_array(text: str) -> Iterator[Any]:
    """Yield the items of a JSON array one at a time, which the json module can't do itself.

    It can read one value and say where it ended, so only the commas in between are left to us.
    """
    position = _skip_spaces(text, 0)
    if text[position] != "[":
        JSON_DECODER.decode(text)  # Fails if this isn't JSON at all.
        raise UnusableFileError(NOT_RECORDS)
    position = _skip_spaces(text, position + 1)
    while not text.startswith("]", position):
        item, position = JSON_DECODER.raw_decode(text, position)
        yield item
        position = _skip_spaces(text, position)
        if text.startswith(",", position):
            comma = position
            position = _skip_spaces(text, comma + 1)
            if text.startswith("]", position):
                raise json.JSONDecodeError("Comma after the last item", text, comma)
        elif not text.startswith("]", position):
            raise json.JSONDecodeError("Expecting a comma or the end of the array", text, position)
    end = _skip_spaces(text, position + 1)
    if end < len(text):
        raise json.JSONDecodeError("Text after the end of the array", text, end)


def _skip_spaces(text: str, position: int) -> int:
    """Return the next position that isn't a space or a line break."""
    while text.startswith((" ", "\n", "\r", "\t"), position):
        position += 1
    return position


def _read_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Look for repeated names here, because a dict silently keeps only the last one."""
    _check_not_repeated([name.strip() for name, _ in pairs])
    return dict(pairs)


# Some numbers can't be written back as JSON. They stay text, and validation reports them.


def _read_int(text: str) -> int | str:
    try:
        return int(text)
    except ValueError:  # Python refuses to read thousands of digits.
        return text


def _read_float(text: str) -> float | str:
    number = float(text)
    return number if math.isfinite(number) else text


JSON_DECODER = json.JSONDecoder(
    object_pairs_hook=_read_object,
    parse_int=_read_int,
    parse_float=_read_float,
    parse_constant=str,  # NaN and Infinity
)


def _check_not_missing(names: set[str]) -> None:
    missing = [column for column in EVENT_FIELD_BY_COLUMN if column not in names]
    if missing:
        raise UnusableFileError(f"Missing required columns: {', '.join(missing)}.")


def _check_not_repeated(names: list[str]) -> None:
    """Refuse to guess which of two columns with the same name is the right one."""
    repeated = [column for column in EVENT_FIELD_BY_COLUMN if names.count(column) > 1]
    if repeated:
        raise UnusableFileError(f"Columns that appear more than once: {', '.join(repeated)}.")


def _check_can_be_saved(row: dict[str, Any]) -> None:
    """Refuse values that JSON can bring in but that would fail when the results are written."""
    if any(_is_nested_deeper_than(MAX_NESTING, value) for value in row.values()):
        raise UnusableFileError(TOO_DEEP)
    try:
        # JSON can escape half a character, such as `\ud800`, which no text file can hold.
        json.dumps(row, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as error:
        raise UnusableFileError("The file has characters that are not valid text.") from error


def _is_nested_deeper_than(levels: int, value: Any) -> bool:
    if isinstance(value, dict):
        value = list(value.values())
    if not isinstance(value, list):
        return False
    return levels == 0 or any(_is_nested_deeper_than(levels - 1, item) for item in value)
