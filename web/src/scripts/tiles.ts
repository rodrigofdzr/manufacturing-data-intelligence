// The values of a row, as the tiles that `ObjectTiles.astro` shows.
import data from "../data/page.json";

export interface Tile {
  name: string;
  value: string;
  type?: string;
}

/** The fields that decide what happens to a row, and what that is. */
export interface Case {
  fields: string[];
  is: "key" | "good" | "defective" | "downtime" | "duplicate";
}

/** Two cycles of a machine can't have the same moment. */
export const KEY_FIELDS = ["timestamp", "machine_id"];

type Journey = (typeof data.journeys)[number];
type FieldError = NonNullable<Journey["invalid_row"]>["errors"][number];

export const dictTiles = (cells: Record<string, string>): Tile[] =>
  Object.entries(cells).map(([name, value]) => ({ name, value: quoted(value) }));

export const eventTiles = (event: NonNullable<Journey["event"]>): Tile[] =>
  Object.entries(event).map(([name, value]) => ({
    name,
    value: withoutPython(value),
    type: data.classes.CycleEvent[name as keyof typeof data.classes.CycleEvent],
  }));

export const errorTiles = ({ field, code, raw_value: raw, message }: FieldError): Tile[] => [
  { name: "field", value: field ?? "None" },
  { name: "code", value: code.toUpperCase() },
  // A duplicate has no single wrong field, so it keeps every value that was repeated.
  { name: "raw_value", value: typeof raw === "string" ? quoted(raw) : Object.values(raw).map(quoted).join(" and ") },
  { name: "message", value: message },
];

const quoted = (value: string) => `"${value}"`;

/** `datetime(2026, 11, 2, 6, 0)` is `2026-11-02 06:00`, and `ProductionStatus.COMPLETED` is `COMPLETED`. */
function withoutPython(value: string): string {
  const date = value.match(/^datetime\((.+)\)$/)?.[1].split(", ").map((part) => part.padStart(2, "0"));
  if (date) return `${date.slice(0, 3).join("-")} ${date.slice(3).join(":")}`;
  return value.replace(/^'|'$/g, "").replace(/^ProductionStatus\./, "");
}
