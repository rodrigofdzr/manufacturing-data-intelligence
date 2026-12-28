// Sends a file to the API and gets back what the page needs to show it.

// The security policy in index.html lists both addresses too.
const PUBLIC_API = "https://ca-mdi-api.purplemeadow-1655e657.westus3.azurecontainerapps.io";
const LOCAL_API = "http://127.0.0.1:8000";

const LARGEST_FILE = 10 * 1024 * 1024;

const TRY_AGAIN = "Try again in a few minutes. The sample data still works.";
const NOT_REACHED =
  `The service couldn't be reached, or it took too long to answer. Check your connection. ${TRY_AGAIN}`;
export const UNEXPECTED_ANSWER = `The service gave an unexpected answer. ${TRY_AGAIN}`;
const WRONG_TYPE = "This type of file isn't supported. Choose a .csv or .json file.";
const TOO_LARGE = "This file is larger than 10 MB. Choose a smaller file.";
const CANNOT_SAVE = "The service can't save files right now. Try again later. The sample data still works.";
const NO_LONGER_AVAILABLE = "The results of this file are no longer available. Upload the file again.";

// Its message is written for the visitor.
export class UploadError extends Error {}

export function chooseApi(pageHost) {
  return ["127.0.0.1", "localhost"].includes(pageHost) ? LOCAL_API : PUBLIC_API;
}

export async function uploadFile(file, { api, send = fetch }) {
  // The API checks both too. Checking here first saves the visitor from waiting for the answer.
  if (!/\.(csv|json)$/i.test(file.name)) throw new UploadError(WRONG_TYPE);
  if (file.size > LARGEST_FILE) throw new UploadError(TOO_LARGE);

  const form = new FormData();
  form.append("file", file);
  const analyses = `${api}/api/v1/analyses`;

  const upload = await ask(send, analyses, { method: "POST", body: form });
  const { analysis_id: id, snapshot } = readAnswer(upload);
  if (!id || !snapshot) throw new UploadError(UNEXPECTED_ANSWER);

  const reading = await ask(send, `${analyses}/${id}/metrics/summary`);
  if (reading.status === 404) throw new UploadError(NO_LONGER_AVAILABLE);
  return { report: readAnswer(reading), snapshot };
}

async function ask(send, address, options) {
  let response;
  try {
    response = await send(address, options);
  } catch {
    // Browsers don't say why. It can also be an error of the hosting platform, which the page isn't
    // allowed to read.
    throw new UploadError(NOT_REACHED);
  }
  // The hosting platform can answer with a web page instead of JSON.
  const content = await response.json().catch(() => null);
  return { ok: response.ok, status: response.status, content };
}

function readAnswer({ ok, content }) {
  if (content === null) throw new UploadError(UNEXPECTED_ANSWER);
  if (!ok) throw new UploadError(explainRefusal(content));
  return content;
}

function explainRefusal({ code, message }) {
  switch (code) {
    case "unusable_file":
      return `This file can't be analyzed. ${message} Correct the file and upload it again.`;
    case "too_many_errors":
    case "too_many_pairs":
      return `${message} Then upload it again.`;
    case "unsupported_file_type":
      return WRONG_TYPE;
    case "content_too_large":
      return TOO_LARGE;
    case "storage_unavailable":
      return CANNOT_SAVE;
    default:
      return UNEXPECTED_ANSWER;
  }
}
