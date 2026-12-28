// Turns a Results Report into the text the page shows. Every figure comes from the report as it is.

const number = new Intl.NumberFormat("en-US");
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
    totalRecords: number.format(metrics.total_records),
    invalidRecords: number.format(dataQuality.invalid_records),
    errorRate: `${number.format(metrics.error_rate_percentage)}%`,
    averageCycleTime: averageOrNoData(metrics.average_cycle_time),
    totalDefects: number.format(metrics.total_defects),
    productionCount: number.format(parts.good_parts),
    defectiveParts: number.format(parts.defective_parts),
  };
}

// With no cycles to average, the report has null, which would otherwise be shown as 0.
function averageOrNoData(average) {
  return average === null ? "No data" : number.format(average);
}
