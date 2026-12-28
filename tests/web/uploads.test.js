import assert from "node:assert/strict";
import { test } from "node:test";

import { chooseApi, UploadError, uploadFile } from "../../web/js/uploads.js";

const API = "http://api.test";
const file = new File(["some records"], "line-4.csv");
const snapshot = { invalid_rows: [] };
const report = { metrics: { total_records: 3 } };

// Stands in for the network. It gives the prepared answers in order and remembers what was asked.
function fakeApi(...answers) {
  const requests = [];
  const send = async (address, options) => {
    requests.push({ address, ...options });
    const answer = answers.shift();
    if (answer instanceof Error) throw answer;
    return answer;
  };
  return { api: API, send, requests };
}

const created = () => Response.json({ analysis_id: "a1b2", snapshot, report }, { status: 201 });

test("uploads a file and gets its whole Analysis back in one request", async () => {
  const network = fakeApi(created());

  assert.deepEqual(await uploadFile(file, network), { report, snapshot });

  assert.equal(network.requests.length, 1);
  const [upload] = network.requests;
  assert.equal(upload.address, "http://api.test/api/v1/analyses");
  assert.equal(upload.method, "POST");
  assert.equal(upload.body.get("file").name, "line-4.csv");
  assert.equal(await upload.body.get("file").text(), "some records");
});

const refusal = (status, code, message = "") => Response.json({ code, message }, { status });

async function explanationFor(...answers) {
  const error = await uploadFile(file, fakeApi(...answers)).then(
    () => assert.fail("The upload should have failed"),
    (reason) => reason,
  );
  assert.ok(error instanceof UploadError, String(error));
  return error.message;
}

test("shows the API's own message when it can't analyze the file", async () => {
  assert.equal(
    await explanationFor(refusal(422, "unusable_file", "Missing required columns: Temperature.")),
    "This file can't be analyzed. Missing required columns: Temperature. Correct the file and upload it again.",
  );
  for (const code of ["too_many_errors", "too_many_pairs"]) {
    assert.equal(
      await explanationFor(refusal(422, code, "The file has too many. Check the columns.")),
      "The file has too many. Check the columns. Then upload it again.",
    );
  }
});

test("says what to do when the API refuses the type, the size or can't save", async () => {
  assert.match(await explanationFor(refusal(415, "unsupported_file_type")), /Choose a \.csv or \.json file/);
  assert.match(await explanationFor(refusal(413, "content_too_large")), /larger than 10 MB\. Choose a smaller file/);
  assert.match(await explanationFor(refusal(503, "storage_unavailable")), /can't save files right now\. Try again later/);
});

test("explains a missing connection", async () => {
  const expected = /couldn't be reached.*Check your connection/;

  assert.match(await explanationFor(new TypeError("Failed to fetch")), expected);
});

test("explains answers it doesn't expect, such as a page from the hosting platform", async () => {
  const answers = [
    new Response("<h1>Bad gateway</h1>", { status: 502 }),
    new Response("<h1>Welcome</h1>"),
    refusal(500, "internal_server_error", "Secret details"),
    refusal(404, "not_found"),
    Response.json(null),
    Response.json("text", { status: 400 }),
    Response.json({ something: "else" }, { status: 201 }),
    Response.json({ analysis_id: "a1b2", snapshot }, { status: 201 }),
  ];
  for (const answer of answers) {
    assert.match(await explanationFor(answer), /^The service gave an unexpected answer\. Try again/);
  }
});

test("refuses a wrong type or size without sending anything", async () => {
  const withSize = (name, size) => ({ name, size });
  const network = fakeApi();

  await assert.rejects(uploadFile(withSize("line-4.xlsx", 10), network), /Choose a \.csv or \.json file/);
  await assert.rejects(uploadFile(withSize("csv", 10), network), /Choose a \.csv or \.json file/);
  await assert.rejects(uploadFile(withSize("line-4.csv", 10_485_761), network), /larger than 10 MB/);
  assert.deepEqual(network.requests, []);
});

test("accepts files of exactly 10 MB, and types in capital letters", async () => {
  const largest = new File([new Uint8Array(10_485_760)], "LINE-4.JSON");

  assert.deepEqual(await uploadFile(largest, fakeApi(created())), { report, snapshot });
});

test("uses the public API, unless the page runs on this computer", () => {
  assert.match(chooseApi("rodrigofdzr.github.io"), /^https:\/\/.+\.azurecontainerapps\.io$/);
  assert.equal(chooseApi("localhost"), "http://127.0.0.1:8000");
  assert.equal(chooseApi("127.0.0.1"), "http://127.0.0.1:8000");
});
