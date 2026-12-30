// Moves the values of a Cycle Event into the Plant Snapshot, one take for each press of Next.
import { findCell, showPanel, type PanelState } from "./panel";
import type { Take } from "./takes";

const READING_TIME = 450; // How long the values are marked before they leave.
const FLIGHT_TIME = 800;

/** Show the event and the panel after some takes, without motion. */
export function showTaken(flow: HTMLElement, state: PanelState) {
  const taken = state.taken!;
  takesOf(flow).forEach((take, index) => {
    for (const field of fieldsOf(flow, take)) field.className = index < taken ? "taken" : "";
  });
  flow.querySelectorAll("[data-take]").forEach((line, index) => {
    line.className = index < taken - 1 ? "" : index === taken - 1 ? "now" : "later";
  });
  showPanel(state);
}

/** Play the take that leads from one state to the next. Returns a function that stops it. */
export function playTake(flow: HTMLElement, before: PanelState, after: PanelState): () => void {
  const take = takesOf(flow)[before.taken!];
  const fields = fieldsOf(flow, take);
  const running: Animation[] = [];
  const chips: HTMLElement[] = [];

  showTaken(flow, after); // The new line of the list is already there to be read.
  showPanel(before);
  for (const field of fields) field.className = "using";

  const timer = setTimeout(() => {
    take.adds.forEach((add, order) => {
      const { chip, flight } = fly(fields[fields.length - 1], add, order);
      chips.push(chip);
      running.push(flight);
    });
    for (const field of fields) field.className = "taken";
    Promise.all(running.map((flight) => flight.finished)).then(
      () => {
        chips.forEach((chip) => chip.remove());
        showPanel(after);
      },
      () => {}, // Stopped, because the presenter has already moved on.
    );
  }, READING_TIME);

  return () => {
    clearTimeout(timer);
    running.forEach((flight) => flight.cancel());
    chips.forEach((chip) => chip.remove());
  };
}

const takesOf = (flow: HTMLElement): Take[] => JSON.parse(flow.dataset.flow!);
const fieldsOf = (flow: HTMLElement, take: Take) =>
  take.fields.map((name) => flow.querySelector<HTMLElement>(`[data-field="${name}"]`)!);

function fly(from: HTMLElement, { text, to }: Take["adds"][number], order: number) {
  const start = from.getBoundingClientRect();
  const end = findCell(to)!.getBoundingClientRect();
  const chip = document.createElement("span");
  chip.className = "chip";
  chip.textContent = text;
  // Two chips that leave from the same value start one below the other.
  const top = start.top + order * start.height;
  chip.style.left = `${start.left}px`;
  chip.style.top = `${top}px`;
  document.body.append(chip);
  const x = end.left + end.width / 2 - start.left - chip.offsetWidth / 2;
  const y = end.top + end.height / 2 - top - chip.offsetHeight / 2;
  const flight = chip.animate([{ transform: "none" }, { transform: `translate(${x}px, ${y}px)` }], {
    duration: FLIGHT_TIME,
    easing: "cubic-bezier(0.6, 0, 0.2, 1)",
    fill: "forwards",
  });
  return { chip, flight };
}
