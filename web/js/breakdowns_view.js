// Draws the lists of Machines and of Products, and the grid of every Machine and Product pair.

import { explainLimit, readCycleTimes, readGrid, readOutputs } from "./breakdowns.js";
import { createElement } from "./elements.js";

const measures = document.querySelector("#grid-measures");
const grid = document.querySelector("#grid");

let shownReport;

measures.addEventListener("change", showGrid);

// A scroll area can only be scrolled from the keyboard if it can have focus. One that fits doesn't need it.
const sizes = new ResizeObserver((entries) => {
  for (const { target } of entries) {
    const area = target.closest(".scroll-area");
    const fits = area.scrollHeight <= area.clientHeight && area.scrollWidth <= area.clientWidth;
    area.toggleAttribute("data-scrolls", !fits);
    if (fits) area.removeAttribute("tabindex");
    else area.tabIndex = 0;
  }
});
for (const area of document.querySelectorAll(".scroll-area")) {
  sizes.observe(area);
  sizes.observe(area.querySelector("table"));
}

export function showBreakdowns(report) {
  shownReport = report;
  const isEmpty = Object.keys(report.machines).length === 0;
  document.querySelector("#no-machines").hidden = !isEmpty;
  document.querySelector("#breakdowns").hidden = isEmpty;

  const limit = document.querySelector("#list-limit");
  limit.textContent = explainLimit(report);
  limit.hidden = limit.textContent === "";

  showOutputs("#machines", report.machines, readCycleTimes(report.machines));
  showOutputs("#products", report.products);
  showGrid();
}

// Only Machines have cycle times.
function showOutputs(selector, outputs, cycleTimes = []) {
  const rows = readOutputs(outputs).map((output, index) =>
    createElement(
      "tr",
      {},
      createElement(
        "th",
        { scope: "row" },
        output.name,
        createElement(
          "div",
          { className: "bars" },
          ...createBar("good", output.goodLength),
          ...createBar("defective", output.defectiveLength),
        ),
      ),
      createElement("td", {}, output.goodParts),
      createElement("td", {}, output.defectiveParts),
      ...cycleTimes.slice(index, index + 1).map(createShadedCell),
    ),
  );
  document.querySelector(selector).replaceChildren(...rows);
}

// Zero has no bar at all, because even an empty one would show its outline.
function createBar(kind, length) {
  if (length === 0) return [];
  const bar = createElement("span", { className: `bar ${kind}` });
  bar.style.setProperty("--length", length);
  return [bar];
}

function showGrid() {
  const measure = measures.querySelector(":checked").value;
  const { products, machines } = readGrid(shownReport, measure);
  grid.dataset.measure = measure;

  document.querySelector("#grid-products").replaceChildren(
    createElement(
      "tr",
      {},
      createElement("th", { scope: "col" }, "Machine"),
      ...products.map((name) => createElement("th", { scope: "col" }, createShortName(name))),
    ),
  );
  document.querySelector("#grid-machines").replaceChildren(
    ...machines.map(({ name, cells }) =>
      createElement(
        "tr",
        {},
        createElement("th", { scope: "row" }, createShortName(name)),
        ...cells.map(createCell),
      ),
    ),
  );
}

// Long names are cut off to keep the grid compact. The lists above show them in full.
function createShortName(name) {
  return createElement("span", { className: "short-name", title: name }, name);
}

function createCell(cell) {
  if (cell === null) {
    const dash = createElement("span", { ariaHidden: "true" }, "–");
    return createElement("td", {}, dash, createElement("span", { className: "for-screen-readers" }, "No records"));
  }
  return createShadedCell(cell);
}

function createShadedCell(cell) {
  const element = createElement("td", { className: "shaded" }, cell.text);
  element.style.setProperty("--shade", cell.shade);
  return element;
}
