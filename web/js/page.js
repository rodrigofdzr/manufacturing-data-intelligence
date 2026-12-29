// Connects the buttons to the data. Everything about showing an Analysis is in analysis_view.js.

import { hideAnalysis, showAnalysis } from "./analysis_view.js";
import { loadJson } from "./load.js";
import { chooseApi, UNEXPECTED_ANSWER, uploadFile, UploadError } from "./uploads.js";

const SAMPLE_REPORT = "sample/results.json";
const SAMPLE_SNAPSHOT = "sample/snapshot.json";
const API = chooseApi(location.hostname);
const SLOW_AFTER_MS = 5000;

const sampleButton = document.querySelector("#try-sample");
const sampleStatus = document.querySelector("#sample-status");
const uploadButton = document.querySelector("#upload");
const fileInput = document.querySelector("#file");
const messages = document.querySelector("#messages");
const uploadStatus = document.querySelector("#upload-status");
const uploadProgress = document.querySelector("#upload-progress");
const showResultsButton = document.querySelector("#show-results");

// What the visitor asked for last. An answer that arrives after a newer choice must not replace it.
let lastChoice;
let uploadedAnalysis;

for (const link of document.querySelectorAll(".api-documentation")) link.href = `${API}/docs`;

sampleButton.addEventListener("click", showSample);
uploadButton.addEventListener("click", () => {
  if (!isUploading()) fileInput.click();
});
fileInput.addEventListener("change", () => {
  const [file] = fileInput.files;
  if (file && !isUploading()) upload(file);
  // Otherwise, choosing the same file again after correcting it would do nothing.
  fileInput.value = "";
});
showResultsButton.addEventListener("click", showUploadedAnalysis);

async function showSample() {
  const choice = (lastChoice = Symbol("sample"));
  sampleStatus.textContent = "Loading the sample data…";
  try {
    const [report, snapshot] = await Promise.all([loadJson(SAMPLE_REPORT), loadJson(SAMPLE_SNAPSHOT)]);
    if (choice === lastChoice) showAnalysis(report, snapshot);
    sampleStatus.textContent = "";
  } catch (error) {
    console.error(error);
    if (choice === lastChoice) hideAnalysis();
    sampleStatus.textContent = "The sample data couldn't be loaded. Check your connection and try again.";
  }
}

async function upload(file) {
  const choice = (lastChoice = Symbol("upload"));
  sampleStatus.textContent = "";
  showResultsButton.hidden = true;
  setUploading(true);
  const tell = (message) => {
    uploadStatus.textContent = message;
    // On a small screen the messages can be out of sight. Don't move a visitor who opened the sample.
    if (choice === lastChoice) messages.scrollIntoView({ block: "nearest" });
  };
  tell("Analyzing your file…");
  const slowNotice = setTimeout(() => {
    tell(
      "Still working. The service is probably waking up, which can take a few minutes. " +
        "You can look at the sample data while you wait.",
    );
  }, SLOW_AFTER_MS);
  try {
    uploadedAnalysis = await uploadFile(file, { api: API });
    if (choice === lastChoice) {
      showUploadedAnalysis();
    } else {
      tell("Your file is ready.");
      showResultsButton.hidden = false;
    }
  } catch (error) {
    if (error instanceof UploadError) {
      tell(error.message);
    } else {
      // The answer didn't have the figures that the page needs.
      console.error(error);
      hideAnalysis();
      tell(UNEXPECTED_ANSWER);
    }
  } finally {
    clearTimeout(slowNotice);
    setUploading(false);
  }
}

function showUploadedAnalysis() {
  // A sample that is still loading must not replace these results.
  lastChoice = undefined;
  uploadStatus.textContent = "";
  showResultsButton.hidden = true;
  showAnalysis(uploadedAnalysis.report, uploadedAnalysis.snapshot);
}

// The button is never really disabled, because a disabled button would lose the keyboard focus.
function setUploading(isBusy) {
  uploadButton.setAttribute("aria-disabled", isBusy);
  uploadProgress.hidden = !isBusy;
}

function isUploading() {
  return uploadButton.getAttribute("aria-disabled") === "true";
}
