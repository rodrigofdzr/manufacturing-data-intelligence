// The last scene: a visitor chooses the sample or a file of their own, and sees every metric of it.
import { analyze, UploadError } from "./api";
import { showPanel, showSavedSnapshot, streamPanel } from "./panel";
import { resultsOf, type Report, type Table } from "./results";

const WAKING_UP = 6000; // The API answers sooner than this when it is awake.

const root = document.querySelector<HTMLElement>("[data-try]")!;
const find = <T extends HTMLElement>(name: string) => root.querySelector<T>(`[data-${name}]`)!;
const input = find<HTMLInputElement>("file");
const status = find("status");
const sample: Report = JSON.parse(find("sample-report").textContent!);
const scene = root.closest<HTMLElement>("[data-scene]")!;
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let leave = () => {};

/** Stop what is going on, and show the two choices again. */
export function startOver() {
  leave();
  leave = () => {};
  say("");
  showResults(null);
}

function trySample() {
  startOver();
  const rows = sample.metrics.total_records;
  if (calm.matches) showPanel({ rows });
  else leave = streamPanel({ rows }, () => {});
  say(`The figures of ${sample.metadata.source_file}, and the snapshot they come from:`);
  showResults(sample);
}

async function tryFile(file: File) {
  startOver();
  showPanel({ rows: 0 });
  const left = new AbortController();
  const waking = setTimeout(() => say("The API was asleep, and is waking up. This can take about a minute."), WAKING_UP);
  leave = () => {
    left.abort();
    clearTimeout(waking);
  };
  say(`Counting ${file.name}…`);
  try {
    const { report, snapshot } = await analyze(file, left.signal);
    if (left.signal.aborted) return;
    showSavedSnapshot(snapshot, report.data_quality);
    say(`The figures of ${report.metadata.source_file}, and the snapshot they come from:`);
    showResults(report);
  } catch (error) {
    if (left.signal.aborted) return;
    if (!(error instanceof UploadError)) throw error;
    say(error.message, true);
  } finally {
    clearTimeout(waking);
  }
}

function say(text: string, isProblem = false) {
  status.textContent = text;
  status.classList.toggle("problem", isProblem);
}

function showResults(report: Report | null) {
  scene.classList.toggle("answered", report !== null);
  find("results").hidden = report === null;
  root.querySelectorAll<HTMLElement>("[data-before]").forEach((text) => (text.hidden = report !== null));
  if (!report) return;
  const results = resultsOf(report);
  root.querySelectorAll("[data-figure]").forEach((figure, index) => (figure.textContent = results.figures[index].value));
  for (const name of ["machines", "products", "errors"] as const) fill(root.querySelector(`[data-table="${name}"]`)!, results[name]);
}

function fill(place: HTMLElement, { columns, rows, more }: Table) {
  const table = place.querySelector("table")!;
  table.tHead!.rows[0].replaceChildren(...columns.map((text) => cell("th", text, "col")));
  table.tBodies[0].replaceChildren(
    ...rows.map(([first, ...others]) => {
      const line = document.createElement("tr");
      line.append(cell("th", first, "row"), ...others.map((text) => cell("td", text)));
      return line;
    }),
  );
  place.querySelector("[data-more]")!.textContent = more;
}

/** The text can come from a visitor's file, so it is never read as HTML. */
function cell(tag: "th" | "td", text: string, scope = "") {
  const made = document.createElement(tag);
  made.textContent = text;
  if (scope) made.setAttribute("scope", scope);
  return made;
}

find("sample").addEventListener("click", trySample);
find("upload").addEventListener("click", () => input.click());
input.addEventListener("change", () => {
  const file = input.files?.[0];
  input.value = ""; // So that the same file can be chosen again.
  if (file) tryFile(file);
});
