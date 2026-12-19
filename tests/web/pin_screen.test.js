import assert from "node:assert/strict";
import { test } from "node:test";

import { setUnauthorizedHandler } from "../../src/onesheet/web/static/elements.js";
import { createPinScreen, PIN_OPEN_ERROR } from "../../src/onesheet/web/static/pin_screen.js";
import { requestSettings } from "../../src/onesheet/web/static/settings.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function pinDom() {
  const companion = element("companion");
  const input = element("pin-input", "input");
  const button = element("button pin-open", "button", "Open settings");
  const error = element("error pin-error", "p");
  error.hidden = true;
  companion.append(input, button, error);
  return { companion, input, button, error };
}

test("a wrong PIN empties the field and says why", async () => {
  const dom = pinDom();
  const opened = [];
  const requests = [];
  globalThis.fetch = async () => ({
    ok: false,
    status: 403,
    json: async () => ({ detail: "Wrong PIN." }),
  });
  const screen = createPinScreen({
    companion: dom.companion,
    onRequest: () => requests.push(true),
    onOpened: (hash) => opened.push(hash),
  });
  screen.requestPage("#settings-access");
  assert.deepEqual(requests, [true]);
  assert.equal(dom.input.value, "");
  dom.input.value = "0000";
  dom.button.fire("click");
  await flush();
  assert.equal(dom.input.value, "");
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, "Wrong PIN.");
  assert.deepEqual(opened, []);
  assert.equal(PIN_OPEN_ERROR, "Wrong PIN.");
});

test("too many tries is shown and the field is emptied too", async () => {
  const dom = pinDom();
  const opened = [];
  globalThis.fetch = async () => ({
    ok: false,
    status: 429,
    json: async () => ({ detail: "Too many tries. Wait one minute." }),
  });
  const screen = createPinScreen({
    companion: dom.companion,
    onOpened: (hash) => opened.push(hash),
  });
  screen.requestPage("#settings");
  dom.input.value = "7391";
  dom.button.fire("click");
  await flush();
  assert.equal(dom.input.value, "");
  assert.equal(dom.error.textContent, "Too many tries. Wait one minute.");
  assert.deepEqual(opened, []);
});

test("a correct PIN opens the page that was asked for", async () => {
  const dom = pinDom();
  const opened = [];
  globalThis.fetch = async () => jsonResponse({});
  const screen = createPinScreen({
    companion: dom.companion,
    onOpened: (hash) => opened.push(hash),
  });
  screen.requestPage("#settings-players");
  dom.input.value = "7391";
  dom.button.fire("click");
  await flush();
  assert.equal(dom.input.value, "");
  assert.equal(dom.error.hidden, true);
  assert.deepEqual(opened, ["#settings-players"]);
});

test("a 401 answer asks for the PIN first and then opens the requested page", async () => {
  const dom = pinDom();
  const requests = [];
  const opened = [];
  let mode = "unauthorized";
  globalThis.fetch = async (url) => {
    if (url === "/api/settings" && mode === "unauthorized") {
      return {
        ok: false,
        status: 401,
        json: async () => ({ detail: "Enter the PIN." }),
      };
    }
    if (url === "/api/pin/open") {
      mode = "opened";
      return jsonResponse({});
    }
    return jsonResponse({ values: {} });
  };
  const screen = createPinScreen({
    companion: dom.companion,
    onRequest: () => requests.push(true),
    onOpened: (hash) => opened.push(hash),
  });
  setUnauthorizedHandler(() => screen.requestPage("#settings"));
  await assert.rejects(requestSettings());
  assert.deepEqual(requests, [true]);
  dom.input.value = "7391";
  dom.button.fire("click");
  await flush();
  setUnauthorizedHandler(null);
  assert.deepEqual(opened, ["#settings"]);
});
