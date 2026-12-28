// Turns a Results Report into the text the page shows. Every figure comes from the report as it is.

import { formatNumber } from "./numbers.js";

const dateAndTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

export function readFigures(report) {
  const { metadata, metrics, parts, data_quality: dataQuality } = report;
  return {
    sourceFile: metadata.source_file,
    analyzedAt: `${dateAndTime.format(new Date(metadata.generated_at))} UTC`,
    totalRecords: formatNumber(metrics.total_records),
    invalidRecords: formatNumber(dataQuality.invalid_records),
    errorRate: `${formatNumber(metrics.error_rate_percentage)}%`,
    averageCycleTime: averageOrNoData(metrics.average_cycle_time),
    totalDefects: formatNumber(metrics.total_defects),
    productionCount: formatNumber(parts.good_parts),
    defectiveParts: formatNumber(parts.defective_parts),
  };
}

// With no cycles to average, the report has null, which would otherwise be shown as 0.
function averageOrNoData(average) {
  return average === null ? "No data" : formatNumber(average);
}
