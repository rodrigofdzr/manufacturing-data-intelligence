/**
 * Work out the next place in the journeys, going on to the next row after the last step of one.
 * At either end there is nowhere to go, so the answer is null.
 */
export function move({ row, step }, direction, stepCounts) {
  if (direction > 0) {
    if (step + 1 < stepCounts[row]) return { row, step: step + 1 };
    return row + 1 < stepCounts.length ? { row: row + 1, step: 0 } : null;
  }
  if (step > 0) return { row, step: step - 1 };
  return row > 0 ? { row: row - 1, step: stepCounts[row - 1] - 1 } : null;
}
