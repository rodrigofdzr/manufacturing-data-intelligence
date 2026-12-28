// Turns the Machines and Products of a Results Report into the text, bar lengths and shades to draw.
// Lengths and shades go from 0 to 1 and are only for drawing. Every figure comes from the report.

// A real plant fits in this. A file with a different name in every record would freeze the browser.
export const LONGEST_LIST = 100;

const number = new Intl.NumberFormat("en-US");
// Always two decimals, so that the shares line up in the grid.
const share = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2 });

const TEXT_BY_MEASURE = {
  defective_parts: number.format,
  good_parts: number.format,
  share_percentage: (value) => `${share.format(value)}%`,
};

export function explainLimit({ machines, products }) {
  const machineCount = Object.keys(machines).length;
  const productCount = Object.keys(products).length;
  if (machineCount <= LONGEST_LIST && productCount <= LONGEST_LIST) return "";
  return (
    `This file has ${number.format(machineCount)} machine names and ` +
    `${number.format(productCount)} product names. Only the first ${LONGEST_LIST} of each are shown.`
  );
}

// The report describes Machines and Products the same way, so this works for both.
export function readOutputs(outputs) {
  const shown = Object.entries(outputs).slice(0, LONGEST_LIST);
  const largest = Math.max(...shown.map(([, output]) => output.total_parts));
  return shown.map(([name, output]) => ({
    name,
    goodParts: number.format(output.good_parts),
    defectiveParts: number.format(output.defective_parts),
    goodLength: proportion(output.good_parts, largest),
    defectiveLength: proportion(output.defective_parts, largest),
  }));
}

export function readGrid({ machines, products }, measure) {
  const productNames = Object.keys(products).slice(0, LONGEST_LIST);
  const rows = Object.entries(machines)
    .slice(0, LONGEST_LIST)
    .map(([name, machine]) => ({
      name,
      values: productNames.map((product) => readPair(machine.products, product, measure)),
    }));

  const largest = Math.max(...rows.flatMap(({ values }) => values));
  const writeText = TEXT_BY_MEASURE[measure];
  return {
    products: productNames,
    machines: rows.map(({ name, values }) => ({
      name,
      cells: values.map((value) =>
        value === null ? null : { text: writeText(value), shade: proportion(value, largest) },
      ),
    })),
  };
}

// A Machine only lists the Products it has records of. A Product can have any name, even "constructor".
function readPair(products, name, measure) {
  return Object.hasOwn(products, name) ? products[name][measure] : null;
}

function proportion(value, largest) {
  return largest > 0 ? value / largest : 0;
}
