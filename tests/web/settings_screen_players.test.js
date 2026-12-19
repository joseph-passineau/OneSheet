import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createPlayersSettingsScreen,
  PLAYERS_LOAD_ERROR,
} from "../../src/onesheet/web/static/settings_players.js";
import { createScreenSettingsScreen } from "../../src/onesheet/web/static/settings_screen.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function installDocument() {
  globalThis.document = { createElement: (tag) => element("", tag) };
}

function screenDom() {
  const companion = element("companion");
  const error = element("error screen-error", "p");
  error.hidden = true;
  companion.append(error);
  for (const value of ["none", "right", "left", "half"]) {
    const input = element("screen-rotation", "input");
    input.value = value;
    input.checked = value === "none";
    companion.append(input);
  }
  return { companion, error };
}

function playersDom() {
  const companion = element("companion");
  const list = element("players-list");
  const empty = element("hint players-empty", "p");
  empty.hidden = true;
  const error = element("error players-error", "p");
  error.hidden = true;
  companion.append(list, empty, error);
  return { companion, list, empty, error };
}

test("the screen page saves rotation changes and rolls back a failure", async () => {
  installDocument();
  const { companion, error } = screenDom();
  const puts = [];
  let fail = false;
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") {
      return jsonResponse({ values: { screen: { rotation: "none" } } });
    }
    puts.push({ url, body: JSON.parse(options.body) });
    if (fail) return { ok: false, status: 500, json: async () => ({ detail: "Could not save." }) };
    return jsonResponse({});
  };
  const page = createScreenSettingsScreen({ companion, errorElement: error });
  await page.load();
  const inputs = companion.querySelectorAll(".screen-rotation");
  const left = inputs.find((item) => item.value === "left");
  inputs.find((item) => item.value === "none").checked = false;
  left.checked = true;
  companion.fire("change", { target: left });
  await flush();
  assert.deepEqual(puts, [{ url: "/api/settings/screen", body: { rotation: "left" } }]);
  assert.equal(error.hidden, true);

  fail = true;
  const half = inputs.find((item) => item.value === "half");
  left.checked = false;
  half.checked = true;
  companion.fire("change", { target: half });
  await flush();
  assert.equal(error.hidden, false);
  assert.equal(left.checked, true);
});

test("the players page saves the whole list and rolls back a failure", async () => {
  installDocument();
  const { companion, list, error } = playersDom();
  const puts = [];
  let fail = false;
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") {
      return jsonResponse([
        { id: "one", name: "Living room TV", followed: true },
        { id: "two", name: "Kitchen speaker", followed: false },
      ]);
    }
    puts.push({ url, body: JSON.parse(options.body) });
    if (fail) {
      return { ok: false, status: 500, json: async () => ({ detail: "Could not save." }) };
    }
    return jsonResponse({});
  };
  const page = createPlayersSettingsScreen({ companion, errorElement: error });
  await page.load();
  assert.equal(list.children.length, 2);
  const boxes = list.children.map((label) => label.children[0]);
  assert.deepEqual(
    boxes.map((box) => box.checked),
    [true, false],
  );
  boxes[1].checked = true;
  companion.fire("change", { target: boxes[1] });
  await flush();
  assert.deepEqual(puts, [{ url: "/api/settings/players", body: { followed: ["one", "two"] } }]);
  fail = true;
  boxes[0].checked = false;
  companion.fire("change", { target: boxes[0] });
  await flush();
  assert.equal(error.hidden, false);
  assert.deepEqual(
    boxes.map((box) => box.checked),
    [true, true],
  );
});

test("the players page says when no player is found and reports load errors", async () => {
  installDocument();
  const { companion, list, empty, error } = playersDom();
  globalThis.fetch = async () => jsonResponse([]);
  const page = createPlayersSettingsScreen({ companion, errorElement: error });
  await page.load();
  assert.equal(list.children.length, 0);
  assert.equal(empty.hidden, false);
  assert.equal(empty.textContent, "No player found yet. Turn on your TV or your Chromecast.");

  globalThis.fetch = async () => ({ ok: false, status: 500, json: async () => ({}) });
  await page.load();
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, PLAYERS_LOAD_ERROR);
});
