// Filters the Invalid Rows of a Plant Snapshot and turns them into the text the page shows.

export const ROWS_PER_PAGE = 50;

const LONGEST_VALUE = 300;

const ERROR_TYPES = {
  missing_value: {
    name: "Missing value",
    explanation: "A required field has nothing in it.",
  },
  invalid_format: {
    name: "Wrong format",
    explanation: "The value can't be read, such as a word where a number should be.",
  },
  out_of_range: {
    name: "Out of range",
    explanation: "The number can be read, but it is outside the accepted limits.",
  },
  unknown_value: {
    name: "Unknown value",
    explanation: "The production status isn't one of the accepted ones.",
  },
  duplicate_record: {
    name: "Duplicate record",
    explanation: "An earlier valid record has the same timestamp and machine. Only that one counts.",
  },
};

const number = new Intl.NumberFormat("en-US");

export function listErrorTypes(errorsByCode) {
  return Object.entries(ERROR_TYPES).map(([code, { name, explanation }]) => ({
    code,
    name,
    explanation,
    count: `${number.format(errorsByCode[code])} ${errorsByCode[code] === 1 ? "error" : "errors"}`,
  }));
}

// Without an error type, every row matches. The first page is 0.
export function readInvalidRows(invalidRows, { errorType = "", page = 0 } = {}) {
  const matching = invalidRows.filter(
    ({ errors }) => errorType === "" || errors.some(({ code }) => code === errorType),
  );
  const start = page * ROWS_PER_PAGE;
  const shown = matching.slice(start, start + ROWS_PER_PAGE);
  return {
    rows: shown.map((row) => ({
      rowNumber: number.format(row.row_number),
      errors: row.errors.map(describeError),
    })),
    first: shown.length > 0 ? start + 1 : 0,
    last: start + shown.length,
    total: matching.length,
    hasPrevious: page > 0,
    hasNext: start + shown.length < matching.length,
  };
}

function describeError({ field, code, raw_value: rawValue, message }) {
  return {
    field: field ?? "Whole record",
    value: describeValue(rawValue),
    type: ERROR_TYPES[code].name,
    reason: message,
  };
}

// The text is what the file has. The note is what the page says about it, so the two never get mixed up.
export function describeValue(rawValue) {
  if (rawValue === null) return { text: "", note: "Empty (null)" };
  if (rawValue === "") return { text: "", note: "Empty" };
  if (Array.isArray(rawValue) && rawValue.length === 0) return { text: "", note: "Empty list" };
  if (typeof rawValue === "object" && Object.keys(rawValue).length === 0) {
    return { text: "", note: "Empty object" };
  }

  const text = writeValue(rawValue);
  if (text.trim() === "") return { text: "", note: "Only blank space" };
  if (text.length <= LONGEST_VALUE) return { text, note: "" };
  return {
    text: text.slice(0, LONGEST_VALUE),
    note: `First ${LONGEST_VALUE} of ${number.format(text.length)} characters`,
  };
}

function writeValue(value) {
  if (typeof value === "string") return showInvisibleCharacters(value);
  if (Array.isArray(value)) return value.map(writePart).join("\n");
  if (typeof value === "object") {
    return Object.entries(value)
      .map(([name, part]) => `${showInvisibleCharacters(name)}: ${writePart(part)}`)
      .join("\n");
  }
  return String(value);
}

// Inside a list or object, JSON keeps empty text visible as "" and nested values on one line.
function writePart(part) {
  const isReadableText = typeof part === "string" && part.trim() !== "";
  return isReadableText ? showInvisibleCharacters(part) : JSON.stringify(part);
}

// Browsers draw nothing for characters such as NUL or a zero-width space, which can be the whole problem.
// Control characters have a visible symbol in Unicode. The others are shown by their code.
function showInvisibleCharacters(text) {
  return text
    .replace(/[\u0000-\u001f]/g, (character) => String.fromCodePoint(0x2400 + character.codePointAt(0)))
    .replace(/\p{Cf}/gu, (character) => {
      const code = character.codePointAt(0).toString(16).toUpperCase().padStart(4, "0");
      return `[U+${code}]`;
    });
}
