// Writes every number on the page in the same way.

export const formatNumber = new Intl.NumberFormat("en-US").format;

// Always two decimals, so that the numbers of a column line up.
export const formatDecimals = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2 }).format;

// With no cycles to average, the report has null, which would otherwise be shown as 0.
export function averageOrNoData(average, format = formatNumber) {
  return average === null ? "No data" : format(average);
}
