import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { chooseApi } from "../../web/js/uploads.js";

const PROJECT = new URL("../../", import.meta.url);

test("the page's code contains no machine, product or file names from the sample", () => {
  const report = JSON.parse(readFileSync(new URL("output/results.json", PROJECT), "utf8"));
  const names = [
    ...Object.keys(report.machines),
    ...Object.keys(report.products),
    report.metadata.source_file,
  ];

  const web = new URL("web/", PROJECT);
  const files = readdirSync(web, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => `${entry.parentPath}/${entry.name}`);
  assert.notEqual(files.length, 0);

  for (const file of files) {
    const code = readFileSync(file, "utf8");
    assert.deepEqual(names.filter((name) => code.includes(name)), [], file);
  }
});

test("the page's security policy lets it call the API", () => {
  const page = readFileSync(new URL("web/index.html", PROJECT), "utf8");
  const allowed = page.match(/connect-src ([^;"]+)/)?.[1].split(" ") ?? [];

  assert.deepEqual(allowed, ["'self'", chooseApi("example.com"), chooseApi("localhost")]);
});
