// Shows how `yield` works: the loop and the reader take turns, and only one row is on its way.
import { findCell, showPanel } from "./panel";

export interface Turn {
  /** `next`: the reader is awake and takes the row. `yield`: the loop has it, and the reader sleeps. */
  phase: "next" | "yield";
  row: number;
  /** Go through every row up to this one. */
  run?: boolean;
}

const TURN_TIME = 650;
const FASTEST_TURN = 300;
const ROWS_ONE_BY_ONE = 4; // After these, only the numbers go on.
const ROWS_PER_STEP = 50; // The panel has the counts after every 50 rows.

export const NOT_STARTED: Turn = { phase: "yield", row: 0 };

const stage = document.querySelector<HTMLElement>("[data-turns]")!;
const total = Number(stage.dataset.turns);
const card = stage.querySelector<HTMLElement>("[data-card]")!;
const left = stage.querySelector<HTMLElement>("[data-left]")!;
const tickets = [...stage.querySelectorAll<HTMLElement>(".tape li")];
const actor = (phase: Turn["phase"]) => stage.querySelector<HTMLElement>(`[data-actor="${phase}"]`)!;
const slot = (phase: Turn["phase"]) => stage.querySelector<HTMLElement>(`[data-slot="${phase}"]`)!;
const format = (value: number) => value.toLocaleString("en");

export function showTurn({ phase, row }: Turn) {
  const readerIsAwake = phase === "next";
  actor("next").classList.toggle("asleep", !readerIsAwake);
  actor("yield").classList.toggle("asleep", readerIsAwake);
  say("next", readerIsAwake ? `takes row ${format(row)}` : row > 0 ? "sleeps at yield" : "hasn't started");
  say("yield", readerIsAwake ? "waits" : row > 0 ? `counts row ${format(row)}` : "needs a row");

  slot(phase).append(card);
  card.hidden = row === 0;
  card.textContent = `Row ${format(row)}`;
  left.textContent = format(total - row);
  const first = Math.min(Math.max(row - 2, 1), total - tickets.length + 1);
  tickets.forEach((ticket, index) => {
    ticket.textContent = format(first + index);
    ticket.classList.toggle("read", first + index <= row);
  });
}

function say(phase: Turn["phase"], text: string) {
  actor(phase).querySelector("[data-says]")!.textContent = text;
}

/** Play what leads from one turn to the next. Returns a function that stops it. */
export function playTurn(before = NOT_STARTED, after: Turn): () => void {
  const running = new Set<Animation>();
  const chips = new Set<HTMLElement>();
  let counting: ReturnType<typeof setInterval>;

  function move(element: HTMLElement, frames: Keyframe[], duration: number) {
    const animation = element.animate(frames, { duration, easing: "cubic-bezier(0.6, 0, 0.2, 1)" });
    running.add(animation);
    return animation.finished;
  }

  function addChip(text: string, { left, top }: DOMRect, look = "") {
    const chip = document.createElement("span");
    chip.className = `chip ${look}`;
    chip.textContent = text;
    chip.style.left = `${left}px`;
    chip.style.top = `${top}px`;
    document.body.append(chip);
    chips.add(chip);
    return chip;
  }

  /** The loop is done with its row, and calls `next()`. The reader wakes up and takes another one. */
  async function ask(row: number, time: number) {
    const [from, to] = [actor("yield"), actor("next")].map((element) => element.getBoundingClientRect());
    const signal = addChip("next()", from, "signal");
    const call = move(signal, [{ transform: "none" }, { transform: `translate(${to.right - from.left - signal.offsetWidth}px, ${to.top - from.top}px)` }], time);
    if (!card.hidden) {
      const [start, end] = [card, findCell("valid")!].map((element) => element.getBoundingClientRect());
      const counted = addChip(card.textContent!, start);
      card.hidden = true;
      const x = end.right - start.left - counted.offsetWidth;
      const y = end.bottom - start.top - counted.offsetHeight;
      move(counted, [{ transform: "none" }, { transform: `translate(${x}px, ${y}px)` }], time).then(
        () => {
          counted.remove();
          showPanel({ rows: row - 1, changed: ["valid"] });
        },
        () => {},
      );
    }
    await call;
    signal.remove();
    const ticket = tickets.find((ticket) => ticket.textContent === format(row))!.getBoundingClientRect();
    showTurn({ phase: "next", row });
    await comeFrom(ticket, time);
  }

  /** The reader gets to `yield row`: the row goes to the loop, and the reader falls asleep. */
  async function give(row: number, time: number) {
    const hand = card.getBoundingClientRect();
    showTurn({ phase: "yield", row });
    await comeFrom(hand, time);
  }

  function comeFrom(start: DOMRect, time: number) {
    const end = card.getBoundingClientRect();
    const there = `translate(${start.left - end.left}px, ${start.top - end.top}px) scale(${start.width / end.width}, ${start.height / end.height})`;
    return move(card, [{ transform: there }, { transform: "none" }], time);
  }

  async function run() {
    let time = TURN_TIME;
    await give(before.row, time);
    for (let row = before.row + 1; row <= ROWS_ONE_BY_ONE; row++) {
      time = Math.max(time * 0.65, FASTEST_TURN);
      await ask(row, time);
      await give(row, time);
    }
    let rows = 0;
    counting = setInterval(() => {
      rows = Math.min(rows + ROWS_PER_STEP, after.row);
      showTurn({ phase: "yield", row: rows });
      showPanel({ rows });
      if (rows === after.row) clearInterval(counting);
    }, 60);
  }

  showTurn(before);
  const playing = after.run ? run() : after.phase === "next" ? ask(after.row, TURN_TIME) : give(after.row, TURN_TIME);
  playing.catch(() => {}); // Stopped, because the presenter has already moved on.

  return () => {
    clearInterval(counting);
    running.forEach((animation) => animation.cancel());
    chips.forEach((chip) => chip.remove());
  };
}
