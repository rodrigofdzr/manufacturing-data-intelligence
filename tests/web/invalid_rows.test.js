import assert from "node:assert/strict";
import { test } from "node:test";

import { describeValue, listErrorTypes, readInvalidRows, ROWS_PER_PAGE } from "../../web/js/invalid_rows.js";

const missing = { field: "Temperature", code: "missing_value", raw_value: "", message: "Must not be empty" };
const negative = { field: "Cycle Time", code: "out_of_range", raw_value: "-5", message: "Must be >= 0" };

test("shows the row number, field, original value and reason of an error", () => {
  const { rows } = readInvalidRows([{ row_number: 1204, errors: [negative] }]);

  assert.deepEqual(rows, [
    {
      rowNumber: "1,204",
      errors: [
        {
          field: "Cycle Time",
          value: { text: "-5", note: "" },
          type: "Out of range",
          reason: "Must be >= 0",
        },
      ],
    },
  ]);
});

test("says that an error without a field is about the whole record", () => {
  const surplus = { field: null, code: "invalid_format", raw_value: ["16"], message: "Too many values" };

  const { rows } = readInvalidRows([{ row_number: 1, errors: [surplus] }]);

  assert.equal(rows[0].errors[0].field, "Whole record");
});

test("filters by error type, and still shows every error of the rows it finds", () => {
  const invalidRows = [
    { row_number: 1, errors: [missing] },
    { row_number: 2, errors: [missing, negative] },
  ];

  const found = readInvalidRows(invalidRows, { errorType: "out_of_range" });

  assert.equal(found.total, 1);
  assert.equal(found.rows[0].rowNumber, "2");
  assert.deepEqual(found.rows[0].errors.map(({ type }) => type), ["Missing value", "Out of range"]);
});

test("splits many rows into pages", () => {
  const invalidRows = Array.from({ length: ROWS_PER_PAGE * 2 + 1 }, (_, index) => ({
    row_number: index + 1,
    errors: [missing],
  }));
  const readPage = (page) => {
    const { rows, ...position } = readInvalidRows(invalidRows, { page });
    return { ...position, rowNumbers: [rows[0].rowNumber, rows.at(-1).rowNumber] };
  };

  assert.equal(ROWS_PER_PAGE, 50);
  assert.deepEqual(readPage(0), {
    first: 1, last: 50, total: 101, hasPrevious: false, hasNext: true, rowNumbers: ["1", "50"],
  });
  assert.deepEqual(readPage(2), {
    first: 101, last: 101, total: 101, hasPrevious: true, hasNext: false, rowNumbers: ["101", "101"],
  });
});

test("has no rows when nothing matches", () => {
  assert.deepEqual(readInvalidRows([{ row_number: 1, errors: [missing] }], { errorType: "unknown_value" }), {
    rows: [], first: 0, last: 0, total: 0, hasPrevious: false, hasNext: false,
  });
});

test("lists every error type with its count from the report and an explanation", () => {
  const types = listErrorTypes({
    missing_value: 1200, invalid_format: 2, out_of_range: 6, unknown_value: 0, duplicate_record: 1,
  });

  assert.deepEqual(types.map(({ code, name, count }) => [code, name, count]), [
    ["missing_value", "Missing value", "1,200 errors"],
    ["invalid_format", "Wrong format", "2 errors"],
    ["out_of_range", "Out of range", "6 errors"],
    ["unknown_value", "Unknown value", "0 errors"],
    ["duplicate_record", "Duplicate record", "1 error"],
  ]);
  assert.ok(types.every(({ explanation }) => explanation.length > 0));
});

test("shows original values as they are, and says so when there is nothing to see", () => {
  const cases = [
    ["abc", { text: "abc", note: "" }],
    [" 5 ", { text: " 5 ", note: "" }],
    [42.5, { text: "42.5", note: "" }],
    [0, { text: "0", note: "" }],
    [false, { text: "false", note: "" }],
    ["", { text: "", note: "Empty" }],
    [null, { text: "", note: "Empty (null)" }],
    ["  ", { text: "", note: "Only blank space" }],
    [[], { text: "", note: "Empty list" }],
    [{}, { text: "", note: "Empty object" }],
  ];
  for (const [rawValue, expected] of cases) {
    assert.deepEqual(describeValue(rawValue), expected, JSON.stringify(rawValue));
  }
});

test("shows lists and objects one part per line, with their empty parts visible", () => {
  assert.equal(describeValue(["16", "", null, 7]).text, '16\n""\nnull\n7');
  assert.equal(
    describeValue({ Timestamp: "2026-01-01T08:00:00", "Machine ID": "Press", Extra: { a: [1] } }).text,
    'Timestamp: 2026-01-01T08:00:00\nMachine ID: Press\nExtra: {"a":[1]}',
  );
});

test("makes invisible characters visible", () => {
  assert.equal(describeValue("MC\0\n1").text, "MC␀␊1");
  assert.equal(describeValue("Completed\u200b").text, "Completed[U+200B]");
});

test("cuts very long values and says how long they are", () => {
  assert.deepEqual(describeValue("x".repeat(12345)), {
    text: "x".repeat(300),
    note: "First 300 of 12,345 characters",
  });
});
