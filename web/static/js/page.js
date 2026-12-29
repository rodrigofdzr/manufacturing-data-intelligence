// The page is complete without this file. It only shows one step, and one metric, at a time.
import { move } from "./journey.js";

function startJourney(journey) {
  const rows = [...journey.querySelectorAll("[data-row]")];
  const rowButtons = [...journey.querySelectorAll("[data-choose-row]")];
  const moveButtons = [...journey.querySelectorAll("[data-move]")];
  const position = journey.querySelector("[data-position]");
  const stepCounts = rows.map((row) => row.querySelectorAll("[data-step]").length);
  let place = { row: 0, step: 0 };

  function show(next) {
    place = next;
    rows.forEach((row, index) => (row.hidden = index !== place.row));
    rowButtons.forEach((button, index) => button.setAttribute("aria-pressed", index === place.row));
    rows[place.row].querySelectorAll("[data-step]").forEach((step, index) => {
      step.hidden = index !== place.step;
    });
    rows[place.row].querySelectorAll("[data-station]").forEach((station, index) => {
      station.classList.toggle("here", index === place.step);
      station.classList.toggle("passed", index < place.step);
    });
    for (const button of moveButtons) {
      // Not `disabled`, which would drop the keyboard focus at the last step.
      button.setAttribute("aria-disabled", move(place, Number(button.dataset.move), stepCounts) === null);
    }
    position.textContent = `Step ${place.step + 1} of ${stepCounts[place.row]}`;
  }

  function go(direction) {
    const next = move(place, direction, stepCounts);
    if (next) show(next);
  }

  rowButtons.forEach((button, row) => button.addEventListener("click", () => show({ row, step: 0 })));
  for (const button of moveButtons) {
    button.addEventListener("click", () => go(Number(button.dataset.move)));
  }
  journey.addEventListener("keydown", (event) => {
    // Inside code, the arrow keys scroll it sideways.
    if (event.target.closest("pre")) return;
    if (event.key === "ArrowRight") go(1);
    else if (event.key === "ArrowLeft") go(-1);
    else return;
    event.preventDefault();
  });
  journey.classList.add("ready");
  show(place);
}

function startPicker(picker) {
  const buttons = [...picker.querySelectorAll("[data-choose-metric]")];
  const metrics = [...picker.querySelectorAll("[data-metric]")];

  function show(id) {
    metrics.forEach((metric) => (metric.hidden = metric.dataset.metric !== id));
    buttons.forEach((button) => button.setAttribute("aria-pressed", button.dataset.chooseMetric === id));
  }

  buttons.forEach((button) => button.addEventListener("click", () => show(button.dataset.chooseMetric)));
  picker.classList.add("ready");
  show(buttons[0].dataset.chooseMetric);
}

document.querySelectorAll("[data-journey]").forEach(startJourney);
document.querySelectorAll("[data-picker]").forEach(startPicker);
