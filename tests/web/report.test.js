import assert from "node:assert/strict";
import { test } from "node:test";

import { loadReport } from "../../web/js/report.js";

test("loads a report from its address", async () => {
  const report = { metrics: { total_records: 3 } };
  const fetchFile = async (address) => {
    assert.equal(address, "somewhere/results.json");
    return Response.json(report);
  };

  assert.deepEqual(await loadReport("somewhere/results.json", fetchFile), report);
});

test("fails when the server doesn't have the report", async () => {
  const fetchFile = async () => Response.json({ detail: "Not Found" }, { status: 404 });

  await assert.rejects(loadReport("results.json", fetchFile), /404/);
});
