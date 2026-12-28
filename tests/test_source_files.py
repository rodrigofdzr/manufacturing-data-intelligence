"""The formats a source file can have, and the files that can't be analyzed at all."""

import csv
import json
import tracemalloc
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from manufacturing_data_intelligence.core import metrics
from manufacturing_data_intelligence.core.file_errors import (
    TooManyErrorsError,
    TooManyPairsError,
    UnsupportedFileTypeError,
    UnusableFileError,
)
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

SAMPLE_FILE = Path(__file__).parent.parent / "data" / "sample_data.csv"
GENERATED_AT = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

VALID_RECORD = {
    "Timestamp": "2026-01-01 08:00:00",
    "Machine ID": "MC-001",
    "Product ID": "PRD-001",
    "Cycle Time": 10.5,
    "Production Status": "Completed",
    "Defect Count": 0,
    "Temperature": 40,
}

HEADER = "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature"
ROW = "2026-01-01 08:00:00,MC-001,PRD-001,10.5,Completed,0,40"


def analyze(content: str | bytes, file_name: str) -> PlantSnapshot:
    if isinstance(content, str):
        content = content.encode("utf-8")
    return analyze_file(BytesIO(content), file_name, GENERATED_AT)


def analyze_value(column: str, json_text: str) -> PlantSnapshot:
    """Analyze one valid JSON record with one value replaced, exactly as written."""
    record = json.dumps(VALID_RECORD | {column: "REPLACE"}).replace('"REPLACE"', json_text)
    return analyze(f"[{record}]", "production.json")


def as_native_json(value: str) -> Any:
    """Write a CSV value the way a JSON export would: numbers as numbers, blanks as null."""
    if not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return value


def test_same_records_in_csv_and_json_give_the_same_figures_and_row_numbers() -> None:
    text = SAMPLE_FILE.read_text(encoding="utf-8")
    records = [
        {column: as_native_json(value) for column, value in row.items()}
        for row in csv.DictReader(text.splitlines())
    ]

    from_csv = analyze(text, "sample.csv")
    from_json = analyze(json.dumps(records), "sample.json")

    assert from_json.ingestion_audit.valid_records == 2482
    assert from_json.ingestion_audit == from_csv.ingestion_audit
    assert from_json.machines == from_csv.machines
    assert [
        (row.row_number, [(error.field, error.code) for error in row.errors])
        for row in from_json.invalid_rows
    ] == [
        (row.row_number, [(error.field, error.code) for error in row.errors])
        for row in from_csv.invalid_rows
    ]


@pytest.mark.parametrize(
    ("column", "json_text", "code", "raw_value"),
    [
        ("Cycle Time", "null", "missing_value", None),
        ("Machine ID", "null", "missing_value", None),
        ("Machine ID", '" "', "missing_value", " "),
        ("Cycle Time", "-5", "out_of_range", -5),
        ("Temperature", "145.5", "out_of_range", 145.5),
        # The same rule as in CSV, where 1.0 is not a whole number either.
        ("Defect Count", "1.0", "invalid_format", 1.0),
        # Python counts true as 1, which would turn a flag into a figure.
        ("Defect Count", "true", "invalid_format", True),
        ("Cycle Time", "false", "invalid_format", False),
        ("Machine ID", "true", "invalid_format", True),
        ("Production Status", "true", "invalid_format", True),
        ("Machine ID", '["MC-001"]', "invalid_format", ["MC-001"]),
        ("Machine ID", '"MC-001\\u0000"', "invalid_format", "MC-001\0"),
        ("Temperature", '{"value": 40}', "invalid_format", {"value": 40}),
        ("Cycle Time", "[]", "invalid_format", []),
        # Python reads and writes these, but they are not valid JSON, so they are kept as text.
        ("Cycle Time", "NaN", "invalid_format", "NaN"),
        ("Temperature", "-Infinity", "invalid_format", "-Infinity"),
        ("Temperature", "1e999", "invalid_format", "1e999"),
        ("Temperature", "[NaN]", "invalid_format", ["NaN"]),
        ("Cycle Time", "9" * 5000, "invalid_format", "9" * 5000),
        ("Defect Count", "9" * 5000, "invalid_format", "9" * 5000),
    ],
)
def test_json_value_that_cannot_be_used_is_reported_as_it_was_written(
    column: str, json_text: str, code: str, raw_value: Any
) -> None:
    snapshot = analyze_value(column, json_text)

    [error] = snapshot.invalid_rows[0].errors
    assert (error.field, error.code) == (column, code)
    # Comparing JSON tells 1 and true apart, and shows that the value can be saved.
    assert json.dumps(error.raw_value, allow_nan=False) == json.dumps(raw_value)


def test_missing_key_in_one_json_record_is_a_missing_value() -> None:
    shorter = {column: value for column, value in VALID_RECORD.items() if column != "Temperature"}

    snapshot = analyze(json.dumps([VALID_RECORD, shorter]), "production.json")

    [row] = snapshot.invalid_rows
    assert row.row_number == 2
    [error] = row.errors
    assert (error.field, error.code, error.raw_value) == ("Temperature", "missing_value", None)


def test_ids_written_as_json_numbers_are_accepted_as_in_csv() -> None:
    snapshot = analyze_value("Machine ID", "101")

    assert metrics.production_count_by_machine(snapshot) == {"101": 1}


@pytest.mark.parametrize("json_text", ["1767010100000", "1767010100000.0"])
def test_timestamp_in_milliseconds_is_not_guessed(json_text: str) -> None:
    # Python would read this moment in 2025 as the first day of 1767.
    [row] = analyze_value("Timestamp", json_text).invalid_rows

    assert [(error.field, error.code) for error in row.errors] == [("Timestamp", "invalid_format")]


RECORD = json.dumps(VALID_RECORD)
MISSING_ALL = f"Missing required columns: {HEADER.replace(',', ', ')}."
NOT_RECORDS = "The file must be a JSON array of record objects."


@pytest.mark.parametrize(
    ("file_name", "content", "message"),
    [
        ("a.csv", "", "The file is empty."),
        ("a.csv", "\ufeff", "The file is empty."),
        ("a.csv", "\n \n\n", "The file is empty."),
        ("a.csv", "one,two\n1,2\n", MISSING_ALL),
        ("a.csv", f"{HEADER.replace(',', ';')}\n", MISSING_ALL),
        ("a.csv", f"{HEADER.lower()}\n", MISSING_ALL),
        (
            "a.csv",
            "Timestamp,Machine ID,Product ID,Production Status,Defect Count\n",
            "Missing required columns: Cycle Time, Temperature.",
        ),
        ("a.csv", f"{HEADER}, Machine ID \n", "Columns that appear more than once: Machine ID."),
        (
            "a.csv",
            f'{HEADER}\n{ROW}\n"{ROW}\n{ROW}\n',
            "The file is not valid CSV from line 3. Check for a missing quote.",
        ),
        ("a.json", "", "The file is empty."),
        ("a.json", " \n", "The file is empty."),
        ("a.json", '[\n{"a" 1}]', "The file is not valid JSON (line 2, column 6)."),
        ("a.json", f"{RECORD}\n{RECORD}", "The file is not valid JSON (line 2, column 1)."),
        ("a.json", RECORD, NOT_RECORDS),
        ("a.json", "null", NOT_RECORDS),
        ("a.json", f"[{RECORD}, 5]", NOT_RECORDS),
        ("a.json", "[{}]", MISSING_ALL),
        (
            "a.json",
            RECORD.join("[]").replace("Temperature", "Heat"),
            "Missing required columns: Temperature.",
        ),
        (
            "a.json",
            RECORD.join("[]").replace("Product ID", "Machine ID "),
            "Columns that appear more than once: Machine ID.",
        ),
        (
            "a.json",
            RECORD.join("[]").replace("Product ID", "Machine ID"),
            "Columns that appear more than once: Machine ID.",
        ),
        ("a.json", "[" * 100_000, "The file has values that are nested too deeply."),
        (
            "a.json",
            RECORD.join("[]").replace("40", "[" * 500 + "]" * 500),
            "The file has values that are nested too deeply.",
        ),
        (
            "a.json",
            RECORD.join("[]").replace("MC-001", "\\ud800"),
            "The file has characters that are not valid text.",
        ),
    ],
)
def test_unusable_file_gives_one_clear_message(file_name: str, content: str, message: str) -> None:
    with pytest.raises(UnusableFileError) as raised:
        analyze(content, file_name)

    assert str(raised.value) == message


@pytest.mark.parametrize("file_name", ["a.csv", "a.json"])
@pytest.mark.parametrize("encoding", ["latin-1", "utf-16"])
def test_file_in_another_encoding_is_unusable(file_name: str, encoding: str) -> None:
    # The first wrong byte comes long after the reader has started returning rows.
    rows = f"{HEADER}\n" + f"{ROW}\n" * 5000 + ROW.replace("MC-001", "M\u00e1quina")

    with pytest.raises(UnusableFileError, match=r"^The file is not UTF-8 text\.$"):
        analyze(rows.encode(encoding), file_name)


@pytest.mark.parametrize("file_name", ["a.xlsx", "a.txt", "a", "csv", "a.csv.gz"])
def test_unsupported_file_type_is_not_an_unusable_file(file_name: str) -> None:
    with pytest.raises(UnsupportedFileTypeError, match=r"Use a \.csv or \.json file\.") as raised:
        analyze(f"{HEADER}\n{ROW}\n", file_name)

    assert not isinstance(raised.value, UnusableFileError)


def test_file_ending_can_be_in_capitals() -> None:
    assert metrics.valid_records(analyze(f"{HEADER}\n{ROW}\n", "A.CSV")) == 1
    assert metrics.valid_records(analyze(f"[{RECORD}]", "A.JSON")) == 1


@pytest.mark.parametrize(("content", "file_name"), [(f"{HEADER}\n", "a.csv"), ("[]", "a.json")])
def test_file_without_records_still_gives_a_report(content: str, file_name: str) -> None:
    assert metrics.total_records(analyze(content, file_name)) == 0


@pytest.mark.parametrize(
    ("content", "file_name"),
    [(f"{HEADER}\n{ROW}\n", "a.csv"), (f"[{RECORD}]", "a.json")],
)
def test_byte_order_mark_is_ignored(content: str, file_name: str) -> None:
    assert metrics.valid_records(analyze(f"\ufeff{content}", file_name)) == 1


def test_padded_column_names_are_trimmed() -> None:
    padded_header = HEADER.replace(",", " , ")
    padded_record = {f" {column} ": value for column, value in VALID_RECORD.items()}

    assert metrics.valid_records(analyze(f"{padded_header}\n{ROW}\n", "a.csv")) == 1
    assert metrics.valid_records(analyze(json.dumps([padded_record]), "a.json")) == 1


def test_extra_columns_are_ignored() -> None:
    # Whatever they hold: repeated or blank names, a name used inside the code, deep nesting.
    header = f"Shift,{HEADER},Shift,,(surplus values)"
    extra = {"Shift": {"a": [[[[1]]]]}, "": "\ud800", "(surplus values)": 5}
    deep = json.dumps(VALID_RECORD | extra).replace("[[[[1]]]]", "[" * 500 + "]" * 500)

    from_csv = analyze(f"{header}\nnight,{ROW},x,y,z\n", "a.csv")
    from_json = analyze(f"[{deep}]", "a.json")

    for snapshot in (from_csv, from_json):
        assert snapshot.invalid_rows == []
        assert metrics.production_count_by_machine(snapshot) == {"MC-001": 1}


def test_blank_lines_are_not_records() -> None:
    snapshot = analyze(f"\n{HEADER}\n\n{ROW}\n\n{ROW}\n", "a.csv")

    assert metrics.total_records(snapshot) == 2
    assert [row.row_number for row in snapshot.invalid_rows] == [2]


def test_file_stays_open_for_its_owner() -> None:
    for content, file_name in [(f"{HEADER}\n{ROW}\n", "a.csv"), (f"[{RECORD}]", "a.json")]:
        file = BytesIO(content.encode("utf-8"))
        analyze_file(file, file_name, GENERATED_AT)
        assert not file.closed


# Two Field Errors in one row, and a Duplicate Record with one.
FOUR_ERRORS = f"{HEADER}\n{ROW}\n,MC-001,PRD-001,x,Completed,0,40\n{ROW}\n{ROW}\n"


def test_number_of_field_errors_can_be_limited() -> None:
    file = BytesIO(FOUR_ERRORS.encode("utf-8"))

    with pytest.raises(TooManyErrorsError) as raised:
        analyze_file(file, "a.csv", GENERATED_AT, max_field_errors=3)

    assert str(raised.value) == (
        "The file has more than 3 errors, so it was not analyzed. "
        "Check that its columns and values have the right format."
    )


def test_exactly_the_allowed_number_of_field_errors_is_accepted() -> None:
    file = BytesIO(FOUR_ERRORS.encode("utf-8"))

    snapshot = analyze_file(file, "a.csv", GENERATED_AT, max_field_errors=4)

    assert sum(metrics.errors_by_code(snapshot).values()) == 4


def test_field_errors_are_not_limited_by_default() -> None:
    assert metrics.invalid_records(analyze(f"{HEADER}\n" + ",\n" * 30_000, "a.csv")) == 30_000


def test_reading_stops_as_soon_as_there_are_too_many_errors() -> None:
    # The unclosed quote would make the file unusable, but it is never reached.
    file = BytesIO(f'{HEADER}\n,\n,\n"{ROW}'.encode())

    with pytest.raises(TooManyErrorsError):
        analyze_file(file, "a.csv", GENERATED_AT, max_field_errors=7)


def test_json_records_are_not_all_kept_in_memory() -> None:
    # As Python objects, these 50,000 records would take at least twenty times the file's size.
    content = f"[{RECORD}{',{}' * 50_000}]".encode()

    tracemalloc.start()
    with pytest.raises(TooManyErrorsError):
        analyze_file(BytesIO(content), "a.json", GENERATED_AT, max_field_errors=1000)
    _, most_memory = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert most_memory < 5 * len(content)


@pytest.mark.parametrize(
    ("content", "position"),
    [
        (f"[{RECORD},]", f"line 1, column {len(RECORD) + 2}"),
        (f"[{RECORD}", f"line 1, column {len(RECORD) + 2}"),
        (f"[{RECORD}\n{RECORD}]", "line 2, column 1"),
        (f"[{RECORD}]\n]", "line 2, column 1"),
        ("[", "line 1, column 2"),
    ],
)
def test_broken_json_array_says_where_the_problem_is(content: str, position: str) -> None:
    with pytest.raises(UnusableFileError) as raised:
        analyze(content, "a.json")

    assert str(raised.value) == f"The file is not valid JSON ({position})."


def test_spaces_between_json_records_are_allowed() -> None:
    other = RECORD.replace("MC-001", "MC-002")

    assert metrics.valid_records(analyze(f" [\n {RECORD} ,\r\n\t{other} ] \n", "a.json")) == 2


# Three pairs: MC-001 makes two Products, and MC-002 makes one of them too.
THREE_PAIRS = "\n".join(
    [
        HEADER,
        "2026-01-01 08:00:00,MC-001,PRD-001,10.5,Completed,0,40",
        "2026-01-01 08:01:00,MC-001,PRD-002,10.5,Completed,0,40",
        "2026-01-01 08:02:00,MC-001,PRD-001,10.5,Completed,0,40",
        "2026-01-01 08:03:00,MC-002,PRD-001,10.5,Completed,0,40",
    ]
)


def test_number_of_machine_and_product_pairs_can_be_limited() -> None:
    # The unclosed quote is never reached, because reading stops at the third pair.
    file = BytesIO(f'{THREE_PAIRS}\n"{ROW}'.encode())

    with pytest.raises(TooManyPairsError) as raised:
        analyze_file(file, "a.csv", GENERATED_AT, max_pairs=2)

    assert str(raised.value) == (
        "The file has more than 2 different pairs of Machine and Product, so it was not analyzed. "
        "Check that the Machine ID and Product ID columns hold the right values."
    )


def test_exactly_the_allowed_number_of_pairs_is_accepted() -> None:
    file = BytesIO(THREE_PAIRS.encode())

    snapshot = analyze_file(file, "a.csv", GENERATED_AT, max_pairs=3)

    assert metrics.production_count_by_machine(snapshot) == {"MC-001": 3, "MC-002": 1}


def test_pairs_are_not_limited_by_default() -> None:
    many = "\n".join(
        f"2026-01-01 08:00:00,MC-{n},PRD-{n},10.5,Completed,0,40" for n in range(20_000)
    )

    assert len(analyze(f"{HEADER}\n{many}", "a.csv").machines) == 20_000
