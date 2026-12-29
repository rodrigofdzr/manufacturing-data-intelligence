import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const CODE = readFileSync(new URL("../../web/js/theme.js", import.meta.url), "utf8");

// Runs the script the way a browser would: once in the head, and then again for each click.
function openPage({ systemIsDark = false, storage = new Map(), storageIsBlocked = false } = {}) {
  const whenReady = [];
  const whenSystemChanges = [];
  const system = {
    matches: systemIsDark,
    addEventListener: (_, listener) => whenSystemChanges.push(listener),
  };
  const button = { hidden: true, addEventListener: (_, listener) => (button.click = listener) };
  const root = { dataset: {} };
  const refuse = () => {
    throw new Error("Storage is blocked");
  };
  runInNewContext(CODE, {
    document: {
      documentElement: root,
      querySelector: () => button,
      addEventListener: (_, listener) => whenReady.push(listener),
    },
    matchMedia: () => system,
    localStorage: storageIsBlocked
      ? { getItem: refuse, setItem: refuse }
      : { getItem: (key) => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
  });
  const themeBeforeDrawing = root.dataset.theme;
  for (const listener of whenReady) listener();
  return {
    button,
    themeBeforeDrawing,
    readTheme: () => root.dataset.theme,
    changeSystem(isDark) {
      system.matches = isDark;
      for (const listener of whenSystemChanges) listener();
    },
  };
}

test("starts with the theme of the system and follows it", () => {
  const page = openPage({ systemIsDark: true });
  assert.equal(page.themeBeforeDrawing, "dark");
  assert.equal(page.button.hidden, false);
  assert.equal(page.button.textContent, "Use light theme");

  page.changeSystem(false);
  assert.equal(page.readTheme(), "light");
  assert.equal(page.button.textContent, "Use dark theme");
});

test("switches between the themes", () => {
  const page = openPage();

  page.button.click();
  assert.equal(page.readTheme(), "dark");
  assert.equal(page.button.textContent, "Use light theme");

  page.button.click();
  assert.equal(page.readTheme(), "light");
});

test("keeps the visitor's choice for the next visit, whatever the system uses", () => {
  const storage = new Map();
  openPage({ storage }).button.click();

  const nextVisit = openPage({ storage });
  assert.equal(nextVisit.themeBeforeDrawing, "dark");
  nextVisit.changeSystem(false);
  assert.equal(nextVisit.readTheme(), "dark");
});

test("ignores a saved theme that doesn't exist", () => {
  assert.equal(openPage({ storage: new Map([["theme", "purple"]]) }).readTheme(), "light");
});

test("still switches when the browser blocks storage", () => {
  const page = openPage({ storageIsBlocked: true });

  page.button.click();
  assert.equal(page.readTheme(), "dark");
});
