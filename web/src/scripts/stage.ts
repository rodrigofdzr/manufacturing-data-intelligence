// Moves through the scenes and their steps. Without this file, the page shows everything in a list.
import { move } from "./journey.js";
import { playArrival, showRead } from "./arrive";
import { playTake, showTaken } from "./flow";
import { findCell, showPanel, runThrough, streamPanel, type PanelState } from "./panel";
import { startOver } from "./tryit";
import { NOT_STARTED, playTurn, showTurn } from "./turns";

const scenes = [...document.querySelectorAll<HTMLElement>("[data-scene]")];
const panels = scenes.map((scene) => JSON.parse(scene.dataset.panel!) as PanelState[]);
const stepCounts = panels.map((steps) => steps.length);
const links = [...document.querySelectorAll<HTMLAnchorElement>("[data-scene-link]")];
const buttons = [...document.querySelectorAll<HTMLButtonElement>("[data-move]")];
const position = document.querySelector<HTMLElement>("[data-position]")!;
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let place = { row: 0, step: 0 }; // `row` is the scene, as `move` calls it.
let stop = () => {};

function show(next: typeof place, forward = true) {
  stop();
  startOver();
  place = next;
  const scene = scenes[place.row];
  const step = String(place.step + 1);
  scenes.forEach((other) => (other.hidden = other !== scene));

  for (const element of scene.querySelectorAll<HTMLElement>("[data-on]")) {
    element.hidden = !element.dataset.on!.split(" ").includes(step);
  }

  links.forEach((link, index) => {
    if (index === place.row) link.setAttribute("aria-current", "step");
    else link.removeAttribute("aria-current");
    link.style.setProperty("--done", String(index < place.row ? 1 : index > place.row ? 0 : (place.step + 1) / stepCounts[index]));
  });
  for (const button of buttons) {
    // Not `disabled`, which would drop the keyboard focus at the last step.
    button.setAttribute("aria-disabled", String(move(place, Number(button.dataset.move), stepCounts) === null));
  }
  const title = [...scene.querySelectorAll("h2")].find((heading) => heading.offsetParent)!.textContent;
  position.textContent = `${title}, step ${step} of ${stepCounts[place.row]}`;
  history.replaceState(null, "", `#${scene.id}${place.step ? `.${step}` : ""}`);
  scene.scrollTop = 0;
  scrollTo(0, 0);
  // On a phone the list of scenes is wider than the screen.
  const list = links[0].closest("ol")!;
  list.scrollLeft = links[place.row].offsetLeft - list.offsetLeft;

  showStep(scene, panels[place.row][place.step], forward);
}

function showStep(scene: HTMLElement, state: PanelState, forward: boolean) {
  document.body.classList.toggle("no-panel", Boolean(state.hidden));
  const animate = forward && !calm.matches;
  showRead(state.rows);

  if (animate && state.from !== undefined && !state.stream && !state.arrive) {
    playStep(scene, state, false); // What is beside the panel is there from the start.
    if (state.turn) showTurn(NOT_STARTED);
    const isCounting = state.changed || state.taken !== undefined;
    stop = runThrough(state.from, isCounting ? state.rows - 1 : state.rows, () => playStep(scene, state, true));
  } else {
    playStep(scene, state, animate);
  }
}

function playStep(scene: HTMLElement, state: PanelState, animate: boolean) {
  const before = panels[place.row][place.step - 1];
  const flow = [...scene.querySelectorAll<HTMLElement>("[data-flow]")].find((found) => found.offsetParent);
  if (flow) {
    if (animate && state.taken) stop = playTake(flow, before, state);
    else showTaken(flow, state);
    return;
  }

  if (state.turn) {
    showPanel(animate && before ? before : state);
    if (animate) stop = playTurn(before?.turn, state.turn);
    else showTurn(state.turn);
    return;
  }

  const metric = scene.querySelector<HTMLElement>("[data-metrics]:not([hidden]) [data-choose][aria-pressed='true']");
  if (metric) {
    showPanel(JSON.parse(metric.dataset.panel!));
  } else if (state.stream && animate) {
    stop = streamPanel(state, showRead);
  } else if (state.arrive && animate) {
    stop = playArrival(state);
  } else if (state.changed && animate) {
    stop = sendTag(scene, state);
  } else {
    showPanel(state);
  }
}

/** Send the object to the count that it changes, and only then change the count. */
function sendTag(scene: HTMLElement, state: PanelState): () => void {
  showPanel({ ...state, rows: state.rows - 1, changed: [] });
  const tag = [...scene.querySelectorAll<HTMLElement>("[data-tag]")].find((found) => found.offsetParent);
  const cell = findCell(state.changed![0]);
  if (!tag || !cell) {
    showPanel(state);
    return () => {};
  }
  const from = tag.getBoundingClientRect();
  const to = cell.getBoundingClientRect();
  const flyer = document.createElement("div");
  flyer.className = "flyer";
  flyer.style.background = getComputedStyle(tag).borderTopColor;
  Object.assign(flyer.style, { left: `${from.left}px`, top: `${from.top}px`, width: `${from.width}px`, height: `${from.height}px` });
  document.body.append(flyer);
  const flight = flyer.animate(
    [
      { transform: "none" },
      { transform: `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${to.width / from.width}, ${to.height / from.height})` },
    ],
    { duration: 650, delay: 250, easing: "cubic-bezier(0.6, 0, 0.2, 1)" },
  );
  flight.onfinish = () => {
    flyer.remove();
    showPanel(state);
  };
  return () => {
    flight.cancel();
    flyer.remove();
  };
}

function go(direction: number) {
  const next = move(place, direction, stepCounts);
  if (next) show(next, direction > 0);
}

function chooseMetric(button: HTMLElement) {
  const picker = button.closest<HTMLElement>("[data-metrics]")!;
  for (const other of picker.querySelectorAll<HTMLElement>("[data-choose]")) {
    other.setAttribute("aria-pressed", String(other === button));
  }
  for (const answer of picker.querySelectorAll<HTMLElement>("[data-metric]")) {
    answer.hidden = answer.dataset.metric !== button.dataset.choose;
  }
}

function changeMetric(direction: number): boolean {
  const choices = [...scenes[place.row].querySelectorAll<HTMLElement>("[data-metrics]:not([hidden]) [data-choose]")];
  const now = choices.findIndex((choice) => choice.getAttribute("aria-pressed") === "true");
  const next = choices[now + direction];
  if (!next) return choices.length > 0;
  chooseMetric(next);
  showPanel(JSON.parse(next.dataset.panel!));
  return true;
}

function readAddress() {
  const [id, step = "1"] = location.hash.slice(1).split(".");
  const row = Math.max(0, scenes.findIndex((scene) => scene.id === id));
  return { row, step: Math.min(Math.max(Number(step) || 1, 1), stepCounts[row]) - 1 };
}

buttons.forEach((button) => button.addEventListener("click", () => go(Number(button.dataset.move))));
links.forEach((link, row) =>
  link.addEventListener("click", (event) => {
    event.preventDefault();
    show({ row, step: 0 });
  }),
);
for (const button of document.querySelectorAll<HTMLElement>("[data-choose]")) {
  button.addEventListener("click", () => {
    chooseMetric(button);
    showPanel(JSON.parse(button.dataset.panel!));
  });
}
addEventListener("hashchange", () => show(readAddress()));
addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  // Presentation remotes send Page Up and Page Down.
  if (event.key === "ArrowRight" || event.key === "PageDown") go(1);
  else if (event.key === "ArrowLeft" || event.key === "PageUp") go(-1);
  else if (event.key === "ArrowDown" && changeMetric(1)) event.preventDefault();
  else if (event.key === "ArrowUp" && changeMetric(-1)) event.preventDefault();
  else return;
  event.preventDefault();
});

document.body.classList.add("ready");
document.querySelectorAll<HTMLElement>("[data-metrics]").forEach((picker) => chooseMetric(picker.querySelector("[data-choose]")!));
show(readAddress());
