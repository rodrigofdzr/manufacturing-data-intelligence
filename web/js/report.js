// Loads a Results Report. The sample file and the API summary have the same format.

export async function loadReport(address, fetchFile = fetch) {
  const response = await fetchFile(address);
  if (!response.ok) {
    throw new Error(`${address} answered with status ${response.status}`);
  }
  return response.json();
}
