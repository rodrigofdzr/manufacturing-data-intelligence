// Connects the buttons to the report and puts its figures on the page.

import { readFigures } from "./figures.js";
import { loadReport } from "./report.js";

const SAMPLE_REPORT = "sample/results.json";

const sampleButton = document.querySelector("#try-sample");
const status = document.querySelector("#status");
const results = document.querySelector("#results");
const resultsTitle = document.querySelector("#results-title");

sampleButton.addEventListener("click", showSample);

async function showSample() {
  status.textContent = "Loading the sample data…";
  try {
    showFigures(readFigures(await loadReport(SAMPLE_REPORT)));
    status.textContent = "";
  } catch (error) {
    console.error(error);
    results.hidden = true;
    status.textContent = "The sample data couldn't be loaded. Check your connection and try again.";
  }
}

// Text from the report is always added as text, never as HTML, because a file can contain anything.
function showFigures({ text, machines }) {
  for (const element of results.querySelectorAll("[data-figure]")) {
    element.textContent = text[element.dataset.figure];
  }
  document.querySelector("#machines").replaceChildren(...machines.map(buildMachineRow));
  document.querySelector("#machines-table").hidden = machines.length === 0;
  document.querySelector("#no-machines").hidden = machines.length > 0;

  results.hidden = false;
  // Moving the focus takes keyboard and screen reader users to the results too.
  resultsTitle.focus({ preventScroll: true });
  results.scrollIntoView();
}

function buildMachineRow({ id, productionCount, barLength }) {
  const name = document.createElement("th");
  name.scope = "row";
  name.textContent = id;

  const bar = document.createElement("span");
  bar.className = "bar";
  bar.style.setProperty("--length", barLength);

  const count = document.createElement("span");
  count.textContent = productionCount;

  const barAndCount = document.createElement("div");
  barAndCount.className = "bar-and-count";
  barAndCount.append(bar, count);

  const cell = document.createElement("td");
  cell.append(barAndCount);

  const row = document.createElement("tr");
  row.append(name, cell);
  return row;
}
