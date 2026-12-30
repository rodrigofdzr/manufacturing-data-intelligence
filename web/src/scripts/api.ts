// Sends a file to the API, and gets back its Plant Snapshot and its Results Report.
import type { Report } from "./results";

export const PUBLIC_API = "https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io";
export const LOCAL_API = "http://127.0.0.1:8000";

const LARGEST_FILE = 10 * 1024 * 1024;
const LONGEST_WAIT = 3 * 60 * 1000;

export interface SavedSnapshot {
  machines: Record<string, SavedMachine>;
}

export interface SavedMachine {
  total_records: number;
  cycle_time_sum: number;
  cycle_time_count: number;
  outputs_by_product: Record<string, { good_parts: number; defective_parts: number; total_defects: number }>;
}

export interface Analysis {
  snapshot: SavedSnapshot;
  report: Report;
}

/** Its message is written for the visitor. */
export class UploadError extends Error {}

const isLocal = () => ["127.0.0.1", "localhost"].includes(location.hostname);

export async function analyze(file: File, left: AbortSignal): Promise<Analysis> {
  // The API checks both too. Checking here first saves the visitor from waiting for the answer.
  if (!/\.(csv|json)$/i.test(file.name)) throw new UploadError("Choose a .csv or .json file.");
  if (file.size > LARGEST_FILE) throw new UploadError("This file is larger than 10 MB. Choose a smaller one.");

  const form = new FormData();
  form.append("file", file);
  let response: Response;
  try {
    response = await fetch(`${isLocal() ? LOCAL_API : PUBLIC_API}/api/v1/analyses`, {
      method: "POST",
      body: form,
      signal: AbortSignal.any([left, AbortSignal.timeout(LONGEST_WAIT)]),
    });
  } catch (error) {
    left.throwIfAborted();
    // Browsers don't say why a request failed.
    const reason = isLocal() ? `This local page needs the API at ${LOCAL_API}. The README says how to start it.` : "Try again in a few minutes.";
    throw new UploadError(`The API couldn't be reached. ${reason} The sample data still works.`, { cause: error });
  }
  // The hosting platform can answer with a web page instead of JSON.
  const answer = await response.json().catch(() => null);
  if (response.ok && answer?.report && answer?.snapshot) return answer;
  // The API writes its messages for people.
  throw new UploadError(answer?.message ?? "The API gave an unexpected answer. Try again in a few minutes. The sample data still works.");
}
