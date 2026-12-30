// Every metric of a Results Report, as the figures and tables that the last scene shows.
interface Output {
  good_parts: number;
  defective_parts: number;
}

export interface Report {
  metadata: { source_file: string };
  // In the page's own data, decimal numbers are written as text.
  metrics: { total_records: number; average_cycle_time: number | string | null; total_defects: number; error_rate_percentage: number | string };
  parts: Output & { total_parts: number };
  data_quality: { errors_by_code: Record<string, number> };
  machines: Record<string, Output & { total_defects: number; average_cycle_time: number | string | null; products: Record<string, { share_percentage: number | string }> }>;
  products: Record<string, Output & { total_defects: number }>;
}

export interface Results {
  figures: { name: string; value: string }[];
  machines: Table;
  products: Table;
  errors: Table;
}

export interface Table {
  columns: string[];
  rows: string[][];
  /** What was left out, because the file has more than fits here. */
  more: string;
}

const MOST_ROWS = 20;
const MOST_COLUMNS = 8;

export function resultsOf({ metrics, parts, data_quality: quality, machines, products }: Report): Results {
  const shownProducts = Object.keys(products).slice(0, MOST_COLUMNS);
  return {
    figures: [
      { name: "Total records", value: whole(metrics.total_records) },
      { name: "Average cycle time", value: decimal(metrics.average_cycle_time) },
      { name: "Total defects", value: whole(metrics.total_defects) },
      { name: "Error rate", value: `${decimal(metrics.error_rate_percentage)}%` },
      { name: "Total parts", value: whole(parts.total_parts) },
      { name: "Good parts", value: whole(parts.good_parts) },
      { name: "Defective parts", value: whole(parts.defective_parts) },
    ],
    machines: table(
      ["Machine", "Production count", "Defective parts", "Defects", "Average cycle", ...shownProducts.map((product) => `share of\n${product}`)],
      Object.entries(machines).map(([id, machine]) => [
        id,
        whole(machine.good_parts),
        whole(machine.defective_parts),
        whole(machine.total_defects),
        decimal(machine.average_cycle_time),
        ...shownProducts.map((product) => (machine.products[product] ? `${Number(machine.products[product].share_percentage).toFixed(1)}%` : "")),
      ]),
      "machines",
    ),
    products: table(
      ["Product", "Good parts", "Defective parts", "Defects"],
      Object.entries(products).map(([id, product]) => [id, whole(product.good_parts), whole(product.defective_parts), whole(product.total_defects)]),
      "products",
    ),
    errors: table(["Errors by type", "Errors"], Object.entries(quality.errors_by_code).map(([code, count]) => [code.replaceAll("_", " "), whole(count)]), "types"),
  };
}

const whole = (value: number) => value.toLocaleString("en");
// Without any cycle there is no average.
const decimal = (value: number | string | null) => (value === null ? "none" : Number(value).toFixed(2));

function table(columns: string[], rows: string[][], what: string): Table {
  const more = rows.length > MOST_ROWS ? `The first ${MOST_ROWS} of ${whole(rows.length)} ${what}` : "";
  return { columns, rows: rows.slice(0, MOST_ROWS), more };
}
