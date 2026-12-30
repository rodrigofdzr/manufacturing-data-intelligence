// Shows the Plant Snapshot as it was after a number of rows. The counts were made by the Python core.

import type { SavedMachine, SavedSnapshot } from "./api";
import type { Turn } from "./turns";

export interface PanelState {
  /** How many rows had been read. */
  rows: number;
  /** What the row on screen has just changed. */
  changed?: string[];
  /** What the row on screen has not changed yet, while its event is still emptying. */
  waiting?: string[];
  /** How many takes of the event on screen are already in the counts. */
  taken?: number;
  /** What a metric reads, or what the text is about. `*` stands for every machine. */
  read?: string[];
  /** Count all rows up to this state, instead of jumping to it. */
  stream?: boolean;
  /** Start after this row, and run through the counts between it and this state. */
  from?: number;
  /** Whose turn it is to have the row, the reader or the loop. */
  turn?: Turn;
  /** Let each row fly from the file into the counts (see `arrive.ts`). */
  arrive?: boolean;
  /** Give the whole screen to the scene. */
  hidden?: boolean;
}

interface Frame {
  valid: number;
  invalid: number;
  machines: Record<string, MachineCounts>;
}

interface MachineCounts {
  total_records: number;
  cycle_time_sum: string;
  cycle_time_count: number;
  products: Record<string, number[]>;
}

const root = document.querySelector<HTMLElement>("[data-panel-root]")!;
const frames: Record<string, Frame> = JSON.parse(document.querySelector("#frames")!.textContent!);

const sampleTable = root.querySelector("table")!;
const MOST_MACHINES = 20;
const MOST_PRODUCTS = 8;
const MOST_STOPS = 18; // So that a long way takes less than a second.

const format = (value: number) => value.toLocaleString("en");

export function showPanel({ rows, changed = [], waiting = [], read = [], taken }: PanelState) {
  // After an upload, the table of that file is there.
  if (!sampleTable.isConnected) root.querySelector("table")!.replaceWith(sampleTable);
  root.querySelector("[data-rows]")!.textContent =
    waiting.length > 0 ? `counting row ${format(rows)}` : `after ${format(rows)} ${rows === 1 ? "row" : "rows"}`;
  for (const count of root.querySelectorAll<HTMLElement>("[data-count]")) {
    const id = count.dataset.count!;
    count.textContent = format(Math.round(valueOf(frames[waiting.includes(id) ? rows - 1 : rows], id)));
  }
  for (const cell of root.querySelectorAll<HTMLElement>("[data-id]")) {
    cell.classList.toggle("changed", matches(cell.dataset.id!, changed));
    cell.classList.toggle("read", matches(cell.dataset.id!, read));
  }
  hideUnknown(rows, taken);
}

/** Show the snapshot of an uploaded file, which has machines and products of its own. */
export function showSavedSnapshot({ machines }: SavedSnapshot, audit: { valid_records: number; invalid_records: number }) {
  showPanel({ rows: 0 });
  root.querySelector("[data-rows]")!.textContent = `after ${format(audit.valid_records + audit.invalid_records)} rows`;
  root.querySelector('[data-count="valid"]')!.textContent = format(audit.valid_records);
  root.querySelector('[data-count="invalid"]')!.textContent = format(audit.invalid_records);

  const all = Object.entries(machines);
  const shown = all.slice(0, MOST_MACHINES);
  const products = [...new Set(shown.flatMap(([, machine]) => Object.keys(machine.outputs_by_product)))].sort().slice(0, MOST_PRODUCTS);

  const table = sampleTable.cloneNode(true) as HTMLTableElement;
  table.querySelectorAll(".absent").forEach((cell) => cell.classList.remove("absent"));
  root.querySelector(".matrix")!.classList.toggle("empty", all.length === 0);
  const [names, productNames] = table.tHead!.rows;
  const productName = productNames.cells[0];
  const line = table.tBodies[0].rows[0];
  names.cells[1].colSpan = Math.max(products.length, 1);
  productNames.replaceChildren(...products.map((product) => withText(productName, product)));
  table.tBodies[0].replaceChildren(...shown.map(([id, machine]) => machineLine(line, id, machine, products)));
  if (all.length > shown.length) table.createCaption().textContent = `The first ${shown.length} of ${format(all.length)} machines`;
  sampleTable.replaceWith(table);
}

/** A line like the sample's: the name, one cell for each product, and then the machine's own counts. */
function machineLine(sample: HTMLTableRowElement, id: string, machine: SavedMachine, products: string[]) {
  const [name, output, ...others] = sample.cells;
  const outputs = Object.values(machine.outputs_by_product);
  const counts = [
    outputs.reduce((sum, { total_defects }) => sum + total_defects, 0),
    machine.total_records,
    Math.round(machine.cycle_time_sum),
    machine.cycle_time_count,
  ];
  const line = document.createElement("tr");
  line.append(
    withText(name, id),
    ...products.map((product) => {
      const cell = output.cloneNode(true) as HTMLElement;
      cell.classList.toggle("absent", !(product in machine.outputs_by_product));
      const { good_parts = 0, defective_parts = 0 } = machine.outputs_by_product[product] ?? {};
      [good_parts, defective_parts].forEach((count, index) => (cell.children[index].textContent = format(count)));
      return cell;
    }),
    ...others.slice(-counts.length).map((cell, index) => withText(cell, format(counts[index]))),
  );
  return line;
}

function withText(sample: HTMLElement, text: string) {
  const cell = sample.cloneNode(true) as HTMLElement;
  cell.textContent = text;
  return cell;
}

/** A snapshot has no line for a machine, and no column for a product, before a row brings it. */
function hideUnknown(rows: number, taken?: number) {
  const now = frames[rows].machines;
  const known = (machine: string, product?: string) => {
    const has = (machines: Frame["machines"]) => Boolean(product ? machines[machine]?.products[product] : machines[machine]);
    // While an event is emptying, its machine comes with the first take, and its product with the second.
    if (taken === undefined || taken >= (product ? 2 : 1)) return has(now);
    return has(frames[rows - 1].machines);
  };
  for (const cell of root.querySelectorAll<HTMLElement>("td[data-id], tbody th[data-id]")) {
    const [machine, part] = cell.dataset.id!.split("/");
    cell.classList.toggle("absent", !known(machine, part.startsWith("PRD") ? part : undefined));
  }
  for (const column of root.querySelectorAll<HTMLElement>("[data-column]")) {
    column.classList.toggle("absent", !Object.keys(now).some((machine) => known(machine, column.dataset.column)));
  }
  root.querySelector(".matrix")!.classList.toggle("empty", !Object.keys(now).some((machine) => known(machine)));
}

/** What the last of these rows has changed: its machine, and its product on that machine. */
export function changesOf(rows: number): { machine: string; product: string; cells: string[] } | null {
  const before = frames[rows - 1].machines;
  const found = Object.entries(frames[rows].machines).find(([id, machine]) => machine.total_records !== before[id]?.total_records);
  if (!found) return null; // An invalid row.
  const [machine, { products }] = found;
  const product = Object.keys(products).find((id) => String(products[id]) !== String(before[machine]?.products[id]));
  const cells = [`${machine}/total_records`];
  if (!before[machine]) cells.push(`${machine}/name`);
  if (product) cells.push(`${machine}/${product}`, `${machine}/${product}/good_parts`, `${machine}/${product}/defective_parts`);
  return { machine, product: product ?? "", cells };
}

function valueOf(frame: Frame, id: string): number {
  if (id === "valid" || id === "invalid") return frame[id];
  const [machineId, part, counter] = id.split("/");
  const machine = frame.machines[machineId];
  if (!machine) return 0;
  if (part === "total_defects") return Object.values(machine.products).reduce((sum, counts) => sum + counts[2], 0);
  if (counter) return machine.products[part]?.[counter === "good_parts" ? 0 : 1] ?? 0;
  return Number(machine[part as "total_records"]);
}

/** `*` + `/total_records` is that column, and `MC-001/*` is that machine's whole line. */
function matches(id: string, patterns: string[]): boolean {
  const [machine, part, counter] = id.split("/");
  return patterns.some((pattern) => {
    const [wantedMachine, wantedPart, wantedCounter] = pattern.split("/");
    const samePart =
      wantedPart === part || wantedPart === "*" || (wantedPart === "products" && part?.startsWith("PRD"));
    return (wantedMachine === "*" ? part !== undefined : wantedMachine === machine) && samePart && wantedCounter === counter;
  });
}

/** Count up through the frames. Returns a function that stops it. */
export function streamPanel(state: PanelState, onFrame: (rows: number) => void): () => void {
  const stops = Object.keys(frames).map(Number).filter((rows) => rows % 50 === 0 && rows >= (state.from ?? 0) && rows <= state.rows);
  let next = 0;
  const timer = setInterval(() => {
    const rows = stops[next++];
    showPanel({ ...state, rows });
    onFrame(rows);
    if (next === stops.length) clearInterval(timer);
  }, 55);
  return () => clearInterval(timer);
}

/** Run quickly through the counts between two rows, forward or back, and then go on. Returns a function that stops it. */
export function runThrough(from: number, to: number, goOn: () => void): () => void {
  const between = Object.keys(frames).map(Number).filter((rows) => rows > Math.min(from, to) && rows < Math.max(from, to));
  if (from > to) between.reverse();
  const every = Math.ceil(between.length / MOST_STOPS);
  const stops = [from, ...between.filter((_, index) => index % every === 0), to];
  let next = 0;
  const step = () => showPanel({ rows: stops[next++] });
  step();
  const timer = setInterval(() => {
    step();
    if (next < stops.length) return;
    clearInterval(timer);
    goOn();
  }, 45);
  return () => clearInterval(timer);
}

export function findCell(id: string): HTMLElement | null {
  return root.querySelector(`[data-id="${id}"]`);
}
