import assert from "node:assert/strict";
import { test } from "node:test";

import { createPairScreen, PAIR_OPEN_ERROR } from "../../src/onesheet/web/static/pair_screen.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function pairDom() {
  const companion = element("companion");
  const input = element("pair-input", "input");
  const button = element("button pair-open", "button", "Start the setup");
  const error = element("error pair-error", "p");
  error.hidden = true;
  companion.append(input, button, error);
  return { companion, input, button, error };
}

test("a wrong number empties the field and says why", async () => {
  const dom = pairDom();
  const requests = [];
  const opened = [];
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, method: options.method, body: JSON.parse(options.body) });
    return {
      ok: false,
      status: 403,
      json: async () => ({ detail: "Wrong number. Look at the display." }),
    };
  };
  const screen = createPairScreen({
    companion: dom.companion,
    onRequest: () => requests.push(true),
    onOpened: () => opened.push(true),
  });
  screen.requestPage();
  assert.deepEqual(requests, [true]);
  dom.input.value = "000000";
  dom.button.fire("click");
  await flush();
  assert.deepEqual(calls, [
    {
      url: "/api/pairing/open",
      method: "POST",
      body: { number: "000000" },
    },
  ]);
  assert.equal(dom.input.value, "");
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, "Wrong number. Look at the display.");
  assert.deepEqual(opened, []);
  assert.equal(PAIR_OPEN_ERROR, "Wrong number. Look at the display.");
});

test("the number may have its space and opens the setup when right", async () => {
  const dom = pairDom();
  const opened = [];
  const bodies = [];
  globalThis.fetch = async (_url, options) => {
    bodies.push(JSON.parse(options.body));
    return jsonResponse({});
  };
  const screen = createPairScreen({
    companion: dom.companion,
    onOpened: () => opened.push(true),
  });
  screen.requestPage();
  dom.input.value = "482 915";
  dom.button.fire("click");
  await flush();
  assert.deepEqual(bodies, [{ number: "482 915" }]);
  assert.equal(dom.input.value, "");
  assert.equal(dom.error.hidden, true);
  assert.deepEqual(opened, [true]);
});

test("the pair screen can show a message after a lost connection", () => {
  const dom = pairDom();
  const screen = createPairScreen({ companion: dom.companion });
  screen.showError("Could not continue. Try again.");
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, "Could not continue. Try again.");
});

test("Enter works like the button", async () => {
  const dom = pairDom();
  const opened = [];
  let prevented = false;
  globalThis.fetch = async () => jsonResponse({});
  const screen = createPairScreen({
    companion: dom.companion,
    onOpened: () => opened.push(true),
  });
  screen.requestPage();
  dom.input.value = "482915";
  dom.input.fire("keydown", {
    key: "Enter",
    preventDefault: () => {
      prevented = true;
    },
  });
  await flush();
  assert.equal(prevented, true);
  assert.deepEqual(opened, [true]);

  const other = pairDom();
  let calls = 0;
  const otherScreen = createPairScreen({
    companion: other.companion,
    onOpened: () => {
      calls += 1;
    },
  });
  otherScreen.requestPage();
  other.input.fire("keydown", { key: "a", preventDefault() {} });
  await flush();
  assert.equal(calls, 0);
});
