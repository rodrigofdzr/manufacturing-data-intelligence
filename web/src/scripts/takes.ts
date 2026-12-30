// How a Cycle Event empties into the Plant Snapshot: which values are used, and what each one adds.
import data from "../data/page.json";
import type { PanelState } from "./panel";
import type { Case } from "./tiles";

type Journey = (typeof data.journeys)[number];

export interface Take {
  /** The fields that this step uses up. */
  fields: string[];
  text: string;
  /** What flies from the event to a count. Nothing, when the values change no count. */
  adds: { text: string; to: string }[];
}

export function takesOf({ row_number: row, event, counts }: Journey): Take[] {
  if (!event || !counts) throw new Error("Only a row that is counted empties into the snapshot");
  const { machine_id: machine, product_id: product } = counts;
  const changed = new Set([...counts.machine, ...counts.output].filter((count) => count.changed).map((count) => count.name));
  const before = data.frames[String(row - 1) as keyof typeof data.frames];
  const isNew = !(machine in before.machines);
  const isPart = changed.has("cycle_time_count");

  const outcome = changed.has("good_parts")
    ? { text: `Completed, with no defects: a good part of ${product}.`, adds: [{ text: "+1", to: `${machine}/${product}/good_parts` }] }
    : changed.has("defective_parts")
      ? {
          text: `Completed, but with a defect: a defective part of ${product}.`,
          adds: [
            { text: "+1", to: `${machine}/${product}/defective_parts` },
            { text: `+${event.defect_count}`, to: `${machine}/total_defects` },
          ],
        }
      : { text: `Downtime: no part of ${product} was made, so there is nothing to add.`, adds: [] };

  return [
    {
      fields: ["machine_id"],
      text: `Where to count. ${isNew ? `${machine} is new, so it gets a line.` : `One more record for ${machine}.`}`,
      adds: [{ text: "+1", to: `${machine}/total_records` }, { text: "+1", to: "valid" }],
    },
    { fields: ["product_id", "production_status", "defect_count"], ...outcome },
    isPart
      ? {
          fields: ["cycle_time"],
          text: "Added to the sum, and one more cycle counted.",
          adds: [
            { text: `+${event.cycle_time}`, to: `${machine}/cycle_time_sum` },
            { text: "+1", to: `${machine}/cycle_time_count` },
          ],
        }
      : { fields: ["cycle_time"], text: `No part, so its ${event.cycle_time} stays out of the average.`, adds: [] },
    { fields: ["timestamp", "temperature"], text: "Already checked. No count needs them.", adds: [] },
  ];
}

/** Which fields make this row a good part, a defective one or Downtime. */
export function caseOf({ event, counts }: Journey): Case {
  const isChanged = (name: string) => counts!.output.some((count) => count.name === name && count.changed);
  if (isChanged("good_parts")) return { is: "good", fields: ["production_status", "defect_count"] };
  if (!isChanged("defective_parts")) return { is: "downtime", fields: ["production_status"] };
  return { is: "defective", fields: [Number(event!.defect_count) > 0 ? "defect_count" : "production_status"] };
}

/** The steps of the event: full at first, and then with one take less in each. The panel starts after row `from`. */
export function stepsOf(journey: Journey, from?: number): PanelState[] {
  const takes = takesOf(journey);
  const countsIn = (some: Take[]) => some.flatMap((take) => take.adds.map((add) => add.to));
  return Array.from({ length: takes.length + 1 }, (_, taken) => ({
    rows: journey.row_number,
    from: taken === 0 ? from : undefined,
    taken,
    changed: countsIn(takes.slice(0, taken)),
    waiting: countsIn(takes.slice(taken)),
  }));
}
