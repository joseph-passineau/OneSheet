import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { clearError, showError } from "../../src/onesheet/web/static/elements.js";
import { createPlayerBox } from "../../src/onesheet/web/static/player_box.js";
import { element } from "./setup_helpers.js";

const STATIC = "src/onesheet/web/static";

function source(name) {
  return readFileSync(`${STATIC}/${name}`, "utf8");
}

test("showError and clearError are shared and word sentences", () => {
  const node = element("error", "p");
  node.hidden = true;
  showError(node, new Error("Try again."), "Fallback.");
  assert.equal(node.hidden, false);
  assert.equal(node.textContent, "Try again.");
  clearError(node);
  assert.equal(node.hidden, true);
});

test("the player checkbox is shared by setup and settings", () => {
  globalThis.document = { createElement: (tag) => element("", tag) };
  const touched = [];
  const box = createPlayerBox(
    { id: "one", name: "Living room TV", followed: true },
    "settings-player",
    (id) => touched.push(id),
  );
  assert.equal(box.label.tagName, "label");
  assert.equal(box.input.type, "checkbox");
  assert.equal(box.input.className, "settings-player");
  assert.equal(box.input.value, "one");
  assert.equal(box.input.checked, true);
  assert.equal(box.name.textContent, "Living room TV");
  box.input.fire("change");
  assert.deepEqual(touched, ["one"]);
});

test("error helpers are not copied and setup does not re-export its texts", async () => {
  const files = [
    "settings_access.js",
    "setup_context.js",
    "diagnostics.js",
    "pin_screen.js",
    "pair_screen.js",
  ];
  for (const name of files) {
    assert.equal(/function (?:showError|clearError)\(/.test(source(name)), false, name);
  }
  assert.equal(/function createPlayerBox\(/.test(source("settings_players.js")), false);
  assert.equal(/function createPlayerBox\(/.test(source("setup_players.js")), false);
  assert.match(source("pin_screen.js"), /createCodeEntry/);
  assert.match(source("pair_screen.js"), /createCodeEntry/);
  const setupModule = await import("../../src/onesheet/web/static/setup.js");
  assert.equal(Object.hasOwn(setupModule, "NO_PLAYERS_TEXT"), false);
  assert.equal(Object.hasOwn(setupModule, "CHECKING_TEXT"), false);
});
