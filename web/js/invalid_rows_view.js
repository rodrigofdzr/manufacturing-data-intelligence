// Lists the Invalid Rows, one page at a time, with a filter by error type.

import { createElement } from "./elements.js";
import { listErrorTypes, readInvalidRows } from "./invalid_rows.js";

const errorTypes = document.querySelector("#error-types");
const rowsShown = document.querySelector("#invalid-rows-shown");
const table = document.querySelector("#invalid-rows-table");
const pages = document.querySelector("#pages");
const previousButton = document.querySelector("#previous-page");
const nextButton = document.querySelector("#next-page");

const number = new Intl.NumberFormat("en-US");

let allRows = [];
let page = 0;

errorTypes.addEventListener("change", () => {
  page = 0;
  showPage();
});
previousButton.addEventListener("click", () => changePage(previousButton, -1));
nextButton.addEventListener("click", () => changePage(nextButton, 1));

export function showInvalidRows(invalidRows, errorsByCode) {
  allRows = invalidRows;
  page = 0;
  document.querySelector("#no-invalid-rows").hidden = invalidRows.length > 0;
  document.querySelector("#invalid-rows-explorer").hidden = invalidRows.length === 0;

  const anyError = { code: "", name: "Any error", count: "", explanation: "" };
  const options = [anyError, ...listErrorTypes(errorsByCode)].map(createErrorType);
  errorTypes.replaceChildren(errorTypes.querySelector("legend"), ...options);
  errorTypes.querySelector("input").checked = true;
  showPage();
}

function createErrorType({ code, name, count, explanation }) {
  const input = createElement("input", { type: "radio", name: "error-type", value: code });
  const label = createElement(
    "label",
    {},
    input,
    createElement("span", { className: "error-type-name" }, name),
    " ",
    createElement("span", { className: "error-type-count" }, count),
  );
  if (explanation === "") return label;

  const description = createElement("p", { id: `about-${code}`, className: "meaning" }, explanation);
  input.setAttribute("aria-describedby", description.id);
  return createElement("div", {}, label, description);
}

// The buttons are never really disabled, because a disabled button would lose the keyboard focus.
function changePage(button, step) {
  if (button.getAttribute("aria-disabled") === "true") return;
  page += step;
  showPage();
  rowsShown.scrollIntoView({ block: "nearest" });
}

function showPage() {
  const errorType = errorTypes.querySelector(":checked").value;
  const { rows, first, last, total, hasPrevious, hasNext } = readInvalidRows(allRows, { errorType, page });

  rowsShown.textContent =
    total === 0
      ? "No row has this type of error."
      : `Showing ${number.format(first)} to ${number.format(last)} of ${number.format(total)}`;
  table.hidden = total === 0;
  for (const body of table.querySelectorAll("tbody")) body.remove();
  table.append(...rows.map(createInvalidRow));

  pages.hidden = !hasPrevious && !hasNext;
  previousButton.setAttribute("aria-disabled", !hasPrevious);
  nextButton.setAttribute("aria-disabled", !hasNext);
}

// Each Invalid Row is a group of table rows, one for each of its errors.
function createInvalidRow({ rowNumber, errors }) {
  const body = createElement("tbody", { role: "rowgroup" });
  errors.forEach((error, index) => {
    const row = createElement("tr", { role: "row" });
    if (index === 0) {
      const label = createElement("span", { className: "row-label" }, "Row ");
      const heading = { scope: "rowgroup", role: "rowheader", rowSpan: errors.length };
      row.append(createElement("th", heading, label, rowNumber));
    }
    row.append(
      createElement("td", { role: "cell" }, error.field),
      createElement("td", { role: "cell" }, ...createValue(error.value)),
      createElement("td", { role: "cell" }, createElement("strong", {}, error.type), " ", error.reason),
    );
    body.append(row);
  });
  return body;
}

// The value from the file has a box around it, so that it can't be confused with the page's own words.
function createValue({ text, note }) {
  const parts = [];
  if (text !== "") parts.push(createElement("span", { className: "original-value" }, text));
  if (note !== "") parts.push(createElement("span", { className: "value-note" }, note));
  return parts;
}
