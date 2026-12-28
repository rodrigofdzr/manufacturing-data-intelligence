// Loads a Results Report or a Plant Snapshot. Both are JSON.

export async function loadJson(address, fetchFile = fetch) {
  const response = await fetchFile(address);
  if (!response.ok) {
    throw new Error(`${address} answered with status ${response.status}`);
  }
  return response.json();
}
