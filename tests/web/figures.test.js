import assert from "node:assert/strict";
import { test } from "node:test";

import { readFigures } from "../../web/js/figures.js";

function buildReport() {
  return {
    metadata: {
      schema_version: "1.0",
      generated_at: "2026-01-05T14:30:00+00:00",
      source_file: "line-4.csv",
    },
    metrics: {
      total_records: 12500,
      average_cycle_time: 48.5,
      total_defects: 1040,
      error_rate_percentage: 1.25,
    },
    parts: { total_parts: 9600, good_parts: 9000, defective_parts: 600 },
    data_quality: { valid_records: 12344, invalid_records: 156, errors_by_code: {} },
  };
}

test("shows the figures of the report, written for people", () => {
  const figures = readFigures(buildReport());

  assert.deepEqual(figures, {
    sourceFile: "line-4.csv",
    analyzedAt: "5 Jan 2026, 14:30 UTC",
    totalRecords: "12,500",
    invalidRecords: "156",
    errorRate: "1.25%",
    averageCycleTime: "48.5",
    totalDefects: "1,040",
    productionCount: "9,000",
    defectiveParts: "600",
  });
});

test("says there is no data when the Average Cycle Time is empty", () => {
  const report = buildReport();
  report.metrics.average_cycle_time = null;

  assert.equal(readFigures(report).averageCycleTime, "No data");
});
