// Lets the first rows fly from the file into the Plant Snapshot, which grows with each of them.
import { changesOf, findCell, showPanel, type PanelState } from "./panel";

const FLIGHT_TIME = 500;
const MACHINES_ARRIVE = 8; // The first rows bring the machines, so they fly slower.

const records = document.querySelector<SVGSVGElement>("[data-records]")!;
const arrived = records.querySelector<SVGGElement>(".arrived")!;
const total = Number(records.dataset.records);
const perLine = Number(records.dataset.perLine);

/** Color the squares of the rows that have been read. */
export function showRead(rows: number) {
  const right = rows < perLine ? 1 - rows / perLine : 0;
  const bottom = 1 - (rows < perLine ? perLine : rows) / total;
  arrived.style.clipPath = `inset(0 ${right * 100}% ${bottom * 100}% 0)`;
}

/** Returns a function that stops it. */
export function playArrival(state: PanelState): () => void {
  const first = state.from! + 1;
  const isAlone = first === state.rows;
  const timers: ReturnType<typeof setTimeout>[] = [];
  const flying = new Set<HTMLElement>();
  showPanel({ rows: state.from! });
  showRead(state.from!);

  let start = 300;
  for (let row = first; row <= state.rows; row++) {
    timers.push(setTimeout(() => launch(row), start));
    start += row <= MACHINES_ARRIVE ? 380 : 110;
  }

  function launch(row: number) {
    showRead(row);
    const { machine, product, cells } = changesOf(row)!;
    // A row on its own shows what it brings. The others are only squares, like in the file.
    const chips = isAlone
      ? [fly(row, `${machine}/name`, machine), fly(row, `${machine}/${product}`, product, 1)]
      : [fly(row, `${machine}/${product || "total_records"}`)];
    Promise.all(chips.map((chip) => chip.finished)).then(
      () => showPanel(row === state.rows ? state : { rows: row, changed: cells }),
      () => {}, // Stopped, because the presenter has already moved on.
    );
  }

  function fly(row: number, to: string, text = "", order = 0) {
    const file = records.getBoundingClientRect();
    const square = file.width / perLine;
    const end = findCell(to)!.getBoundingClientRect();
    const chip = document.createElement("span");
    chip.className = text ? "chip" : "grain";
    chip.textContent = text;
    const left = file.left + ((row - 1) % perLine) * square;
    chip.style.left = `${left}px`;
    document.body.append(chip);
    // Two chips of the same row start one below the other.
    const top = file.top + order * chip.offsetHeight * 1.3;
    chip.style.top = `${top}px`;
    flying.add(chip);
    const x = end.left + (end.width - chip.offsetWidth) / 2 - left;
    const y = end.top + (end.height - chip.offsetHeight) / 2 - top;
    const flight = chip.animate([{ transform: "none" }, { transform: `translate(${x}px, ${y}px)` }], {
      duration: isAlone ? FLIGHT_TIME * 2 : FLIGHT_TIME,
      easing: "cubic-bezier(0.6, 0, 0.2, 1)",
      fill: "forwards",
    });
    flight.finished.then(() => chip.remove(), () => {});
    return flight;
  }

  return () => {
    timers.forEach(clearTimeout);
    for (const chip of flying) {
      chip.getAnimations().forEach((flight) => flight.cancel());
      chip.remove();
    }
  };
}
