import assert from "node:assert/strict";
import { test } from "node:test";

import { NO_PLAYERS_TEXT } from "../../src/onesheet/web/static/setup_context.js";
import {
  PLAYERS_REFRESH_MS,
  PROGRESS_KEY,
  SETUP_POLL_MS,
} from "../../src/onesheet/web/static/setup_state.js";
import {
  fakeStorage,
  flush,
  jsonResponse,
  makeController,
  setupData,
  setupDom,
} from "./setup_helpers.js";

test("players refresh every three seconds without changing a touched box", async () => {
  const dom = setupDom();
  let round = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/players") {
      round += 1;
      return jsonResponse([
        { id: "one", name: "Living room TV", followed: true },
        { id: "two", name: "Basement projector", followed: round > 1 },
      ]);
    }
    return jsonResponse({});
  };
  const { controller, timers } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("players");
  await flush();
  const boxes = dom.playersList.children.map((label) => label.children);
  assert.equal(boxes.length, 2);
  assert.equal(boxes[0][0].checked, true);
  assert.equal(boxes[1][0].checked, false);
  const refreshTimer = timers
    .filter((timer) => timer.delay === PLAYERS_REFRESH_MS && timer.active)
    .at(-1);
  assert.ok(refreshTimer);

  boxes[0][0].checked = false;
  boxes[0][0].fire("change");
  refreshTimer.callback();
  await flush();
  assert.equal(boxes[0][0].checked, false);
  assert.equal(boxes[1][0].checked, true);
});

test("no player found says so and setup keeps the default player choice", async () => {
  const dom = setupDom();
  const calls = [];
  const fetch = async (url, options = {}) => {
    calls.push({ url, method: options.method ?? "GET", body: options.body });
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/players") return jsonResponse([]);
    return jsonResponse({});
  };
  const { controller, done } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("players");
  await flush();
  assert.equal(dom.playersEmpty.hidden, false);
  assert.equal(dom.playersEmpty.textContent, NO_PLAYERS_TEXT);
  dom.playersNext.fire("click");
  await flush();
  assert.equal(
    calls.some((call) => call.url === "/api/settings/players" && call.method === "PUT"),
    false,
  );
  assert.ok(calls.some((call) => call.url === "/api/setup/done" && call.method === "POST"));
  assert.deepEqual(done, [true]);
});

test("when players are listed and all are unticked an empty list is saved", async () => {
  const dom = setupDom();
  const calls = [];
  const fetch = async (url, options = {}) => {
    calls.push({ url, method: options.method ?? "GET", body: options.body });
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/players") {
      return jsonResponse([
        { id: "one", name: "Living room TV", followed: true },
        { id: "two", name: "Kitchen speaker", followed: false },
      ]);
    }
    return jsonResponse({});
  };
  const { controller } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("players");
  await flush();
  dom.playersList.children[0].children[0].checked = false;
  dom.playersNext.fire("click");
  await flush();
  assert.ok(
    calls.some(
      (call) =>
        call.url === "/api/settings/players" &&
        call.method === "PUT" &&
        call.body === JSON.stringify({ followed: [] }),
    ),
  );
});

test("when the player list fails to load setup keeps the default player choice", async () => {
  const dom = setupDom();
  const calls = [];
  const fetch = async (url, options = {}) => {
    calls.push({ url, method: options.method ?? "GET", body: options.body });
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/players") return { ok: false, json: async () => ({}) };
    return jsonResponse({});
  };
  const { controller, done } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("players");
  await flush();
  assert.equal(dom.playersError.hidden, false);
  dom.playersNext.fire("click");
  await flush();
  assert.equal(
    calls.some((call) => call.url === "/api/settings/players" && call.method === "PUT"),
    false,
  );
  assert.deepEqual(done, [true]);
});

test("a 401 with reason pin from the setup poll means setup is done and leaves setup", async () => {
  const dom = setupDom();
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  let calls = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") {
      calls += 1;
      if (calls > 1) {
        return {
          ok: false,
          status: 401,
          json: async () => ({ detail: "Enter the PIN.", reason: "pin" }),
        };
      }
      return jsonResponse(setupData());
    }
    return jsonResponse([]);
  };
  const { controller, done, timers } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.begin();
  const pollTimer = timers.find((timer) => timer.delay === SETUP_POLL_MS && timer.active);
  assert.ok(pollTimer);
  pollTimer.callback();
  await flush();
  assert.deepEqual(done, [true]);
  assert.equal(controller.active, false);
  assert.equal(storage.values.has(PROGRESS_KEY), false);
});

test("when setup ends on another phone this one goes to the display tab", async () => {
  const dom = setupDom();
  let doneOnServer = false;
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData({ done: doneOnServer }));
    return jsonResponse([]);
  };
  const { controller, done, timers } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.begin();
  const pollTimer = timers.find((timer) => timer.delay === SETUP_POLL_MS && timer.active);
  assert.ok(pollTimer);
  doneOnServer = true;
  pollTimer.callback();
  await flush();
  assert.deepEqual(done, [true]);
  assert.equal(storage.values.has(PROGRESS_KEY), false);
  assert.equal(controller.active, false);
});
