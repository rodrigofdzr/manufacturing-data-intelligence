import assert from "node:assert/strict";
import { test } from "node:test";

import { loadJson } from "../../web/js/load.js";

test("loads a file from its address", async () => {
  const report = { metrics: { total_records: 3 } };
  const fetchFile = async (address) => {
    assert.equal(address, "somewhere/results.json");
    return Response.json(report);
  };

  assert.deepEqual(await loadJson("somewhere/results.json", fetchFile), report);
});

test("fails when the server doesn't have the file", async () => {
  const fetchFile = async () => Response.json({ detail: "Not Found" }, { status: 404 });

  await assert.rejects(loadJson("results.json", fetchFile), /404/);
});
