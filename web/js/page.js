// Connects the buttons to the data. Everything about showing an Analysis is in analysis_view.js.

import { hideAnalysis, showAnalysis } from "./analysis_view.js";
import { loadJson } from "./load.js";

const SAMPLE_REPORT = "sample/results.json";
const SAMPLE_SNAPSHOT = "sample/snapshot.json";

const sampleButton = document.querySelector("#try-sample");
const status = document.querySelector("#status");

sampleButton.addEventListener("click", showSample);

async function showSample() {
  status.textContent = "Loading the sample data…";
  try {
    const [report, snapshot] = await Promise.all([loadJson(SAMPLE_REPORT), loadJson(SAMPLE_SNAPSHOT)]);
    showAnalysis(report, snapshot);
    status.textContent = "";
  } catch (error) {
    console.error(error);
    hideAnalysis();
    status.textContent = "The sample data couldn't be loaded. Check your connection and try again.";
  }
}
