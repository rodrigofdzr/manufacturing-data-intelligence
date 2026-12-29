import assert from "node:assert/strict";
import { test } from "node:test";

import {
  explainLimit,
  LONGEST_LIST,
  readCycleTimes,
  readGrid,
  readOutputs,
} from "../../web/js/breakdowns.js";

test("lists the Good Parts and Defective Parts of each Machine or Product", () => {
  const outputs = readOutputs({
    Press: { total_parts: 8000, good_parts: 6000, defective_parts: 2000 },
    Lathe: { total_parts: 2000, good_parts: 2000, defective_parts: 0 },
  });

  assert.deepEqual(outputs, [
    { name: "Press", goodParts: "6,000", defectiveParts: "2,000", goodLength: 0.75, defectiveLength: 0.25 },
    { name: "Lathe", goodParts: "2,000", defectiveParts: "0", goodLength: 0.25, defectiveLength: 0 },
  ]);
});

test("draws no bars when no parts were made", () => {
  const outputs = readOutputs({ Press: { total_parts: 0, good_parts: 0, defective_parts: 0 } });

  assert.deepEqual(outputs, [
    { name: "Press", goodParts: "0", defectiveParts: "0", goodLength: 0, defectiveLength: 0 },
  ]);
});

test("lists nothing when the report has no Machines", () => {
  assert.deepEqual(readOutputs({}), []);
});

test("shades the Average Cycle Time of each Machine from the shortest to the longest", () => {
  const cycleTimes = readCycleTimes({
    Press: { average_cycle_time: 1060 },
    Lathe: { average_cycle_time: 1040.5 },
    Mill: { average_cycle_time: 1079.5 },
  });

  assert.deepEqual(cycleTimes, [
    { text: "1,060.00", shade: 0.5 },
    { text: "1,040.50", shade: 0 },
    { text: "1,079.50", shade: 1 },
  ]);
});

test("says there is no data for a Machine with only Downtime, and leaves it out of the shading", () => {
  const cycleTimes = readCycleTimes({
    Press: { average_cycle_time: null },
    Lathe: { average_cycle_time: 40 },
    Mill: { average_cycle_time: 50 },
  });

  assert.deepEqual(cycleTimes, [
    { text: "No data", shade: 0 },
    { text: "40.00", shade: 0 },
    { text: "50.00", shade: 1 },
  ]);
});

test("shades no cycle time when there is nothing to compare", () => {
  const readShades = (...averages) =>
    readCycleTimes(averages.map((average) => ({ average_cycle_time: average }))).map(({ shade }) => shade);

  assert.deepEqual(readShades(40), [0]);
  assert.deepEqual(readShades(40, 40), [0, 0]);
  assert.deepEqual(readShades(null, null), [0, 0]);
});

function buildReport() {
  return {
    machines: {
      Press: {
        products: {
          Bolt: { good_parts: 4000, defective_parts: 10, share_percentage: 66.67 },
          Nut: { good_parts: 2000, defective_parts: 5, share_percentage: 33.3 },
        },
      },
      Lathe: { products: { Nut: { good_parts: 1000, defective_parts: 0, share_percentage: 100 } } },
    },
    products: { Bolt: {}, Nut: {} },
  };
}

test("has a cell for every pair, with a gap where a Machine has no records of a Product", () => {
  assert.deepEqual(readGrid(buildReport(), "good_parts"), {
    products: ["Bolt", "Nut"],
    machines: [
      { name: "Press", cells: [{ text: "4,000", shade: 1 }, { text: "2,000", shade: 0.5 }] },
      { name: "Lathe", cells: [null, { text: "1,000", shade: 0.25 }] },
    ],
  });
});

test("can show the Defective Parts or the share of each pair instead", () => {
  const texts = (measure) =>
    readGrid(buildReport(), measure).machines.map(({ cells }) => cells.map((cell) => cell?.text));

  assert.deepEqual(texts("defective_parts"), [["10", "5"], [undefined, "0"]]);
  assert.deepEqual(texts("share_percentage"), [["66.67%", "33.30%"], [undefined, "100.00%"]]);
});

test("shades nothing when every pair is at zero", () => {
  const report = buildReport();
  report.machines = { Lathe: report.machines.Lathe };

  assert.deepEqual(readGrid(report, "defective_parts").machines[0].cells[1], { text: "0", shade: 0 });
});

test("accepts names that JavaScript objects already use", () => {
  const report = buildReport();
  report.products = { constructor: {} };

  assert.deepEqual(readGrid(report, "good_parts").machines[0].cells, [null]);
});

test("shortens very long lists, so that a file with a unique name in every record still opens", () => {
  const names = Array.from({ length: LONGEST_LIST + 1 }, (_, index) => `Machine ${index}`);
  const output = {
    total_parts: 1,
    good_parts: 1,
    defective_parts: 0,
    average_cycle_time: 40,
    products: {},
  };
  const many = Object.fromEntries(names.map((name) => [name, output]));

  assert.equal(readOutputs(many).length, LONGEST_LIST);
  assert.equal(readCycleTimes(many).length, LONGEST_LIST);
  const grid = readGrid({ machines: many, products: many }, "good_parts");
  assert.equal(grid.machines.length, LONGEST_LIST);
  assert.equal(grid.products.length, LONGEST_LIST);
});

test("says when a list was shortened, and nothing otherwise", () => {
  const manyNames = Object.fromEntries(Array.from({ length: 1200 }, (_, index) => [`Name ${index}`, {}]));
  const fewNames = Object.fromEntries(Object.entries(manyNames).slice(0, 80));

  assert.equal(explainLimit(buildReport()), "");
  assert.equal(
    explainLimit({ machines: manyNames, products: fewNames }),
    "This file has 1,200 machine names and 80 product names. Only the first 100 of each are shown.",
  );
});
