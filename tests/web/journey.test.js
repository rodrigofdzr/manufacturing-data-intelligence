import assert from "node:assert/strict";
import { test } from "node:test";

import { move } from "../../web/src/scripts/journey.js";

const STEP_COUNTS = [4, 3];

test("goes to the next step of the same row", () => {
  assert.deepEqual(move({ row: 0, step: 1 }, 1, STEP_COUNTS), { row: 0, step: 2 });
});

test("goes on to the first step of the next row", () => {
  assert.deepEqual(move({ row: 0, step: 3 }, 1, STEP_COUNTS), { row: 1, step: 0 });
});

test("goes back to the last step of the row before", () => {
  assert.deepEqual(move({ row: 1, step: 0 }, -1, STEP_COUNTS), { row: 0, step: 3 });
});

test("has nowhere to go before the first step or after the last one", () => {
  assert.equal(move({ row: 0, step: 0 }, -1, STEP_COUNTS), null);
  assert.equal(move({ row: 1, step: 2 }, 1, STEP_COUNTS), null);
});
