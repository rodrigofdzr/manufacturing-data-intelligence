import type { PanelState } from "./panel";

/** Light up in the panel the counts that a figure is made from, such as `ProductOutput.good_parts`. */
export function panelFor(rows: number, reads: string[]): PanelState {
  const read = reads.map((name) => {
    const [owner, count] = name.split(".");
    if (owner === "PlantSnapshot") return "invalid";
    // The panel adds up the defects of each machine.
    return owner === "Machine" || count === "total_defects" ? `*/${count}` : `*/products/${count}`;
  });
  return { rows, read };
}
