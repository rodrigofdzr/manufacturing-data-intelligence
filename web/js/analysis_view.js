// Shows one Analysis: its Results Report and its Plant Snapshot. It doesn't matter where they come from.

import { showBreakdowns } from "./breakdowns_view.js";
import { readFigures } from "./figures.js";
import { showInvalidRows } from "./invalid_rows_view.js";

const results = document.querySelector("#results");
const resultsTitle = document.querySelector("#results-title");

export function showAnalysis(report, snapshot) {
  const figures = readFigures(report);
  for (const element of results.querySelectorAll("[data-figure]")) {
    element.textContent = figures[element.dataset.figure];
  }
  showBreakdowns(report);
  showInvalidRows(snapshot.invalid_rows, report.data_quality.errors_by_code);

  results.hidden = false;
  // Moving the focus takes keyboard and screen reader users to the results too.
  resultsTitle.focus({ preventScroll: true });
  results.scrollIntoView();
}

export function hideAnalysis() {
  results.hidden = true;
}
