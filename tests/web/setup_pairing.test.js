import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ensureOk,
  setUnauthorizedHandler,
  UnauthorizedError,
} from "../../src/onesheet/web/static/elements.js";
import { PAIR_SCREEN_ID } from "../../src/onesheet/web/static/setup_context.js";
import {
  PLAYERS_REFRESH_MS,
  PROGRESS_KEY,
  SETUP_POLL_MS,
} from "../../src/onesheet/web/static/setup_state.js";
import {
  choose,
  fakeStorage,
  flush,
  jsonResponse,
  makeController,
  setupData,
  setupDom,
} from "./setup_helpers.js";

function pairingRefusal(detail = "Type the number shown on the display.") {
  return { ok: false, status: 401, json: async () => ({ detail, reason: "pairing" }) };
}

function pinRefusal(detail = "Enter the PIN.") {
  return { ok: false, status: 401, json: async () => ({ detail, reason: "pin" }) };
}

test("a 401 answer gives its reason to the unauthorized handler, not its sentence", async () => {
  const reasons = [];
  setUnauthorizedHandler((reason) => reasons.push(reason));
  await assert.rejects(ensureOk(pairingRefusal("Enter the PIN."), "Fallback."));
  await assert.rejects(ensureOk(pinRefusal("Wrong number. Look at the display."), "Fallback."));
  setUnauthorizedHandler(null);
  assert.deepEqual(reasons, ["pairing", "pin"]);
});

test("an unauthorized error uses a sentence that fits its reason", () => {
  const pairing = new UnauthorizedError("pairing");
  const pin = new UnauthorizedError("pin");
  assert.equal(pairing.reason, "pairing");
  assert.equal(pairing.message, "Type the number shown on the display.");
  assert.equal(pin.reason, "pin");
  assert.equal(pin.message, "Enter the PIN.");
});

test("during setup a 401 with reason pairing asks for the number and keeps progress", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  const fetch = async () => pairingRefusal();
  const { controller } = makeController(dom, fetch, { storage });
  const result = await controller.load();
  assert.deepEqual(result, { done: false, pairing: true });
  assert.equal(controller.active, true);
  assert.equal(controller.pairing, true);
  assert.deepEqual(JSON.parse(storage.getItem(PROGRESS_KEY)), ["screen"]);
});

test("a 401 with reason pin only is setup done and clears progress", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  const fetch = async () => pinRefusal();
  const { controller } = makeController(dom, fetch, { storage });
  const result = await controller.load();
  assert.deepEqual(result, { done: true });
  assert.equal(controller.active, false);
  assert.equal(storage.values.has(PROGRESS_KEY), false);
});

test("after the right number setup continues at the first step without an answer", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  let calls = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") {
      calls += 1;
      if (calls === 1) return pairingRefusal();
      return jsonResponse(setupData({ rotation: "half" }));
    }
    return jsonResponse([]);
  };
  const { controller } = makeController(dom, fetch, { storage });
  assert.deepEqual(await controller.load(), { done: false, pairing: true });
  const result = await controller.resumeAfterPairing();
  assert.deepEqual(result, { done: false, step: "key" });
  assert.equal(controller.pairing, false);
  assert.equal(dom.rotation.find((input) => input.value === "half").checked, true);
  assert.deepEqual(JSON.parse(storage.getItem(PROGRESS_KEY)), ["screen"]);
});

test("a pairing 401 from a step shows the number screen again then the same step", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  const fetch = async (url, options = {}) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/settings/screen" && options.method === "PUT") return pairingRefusal();
    return jsonResponse({});
  };
  const { controller, shown, timers } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.begin();
  controller.onShown("screen");
  setUnauthorizedHandler(() => controller.requirePairing());
  choose(dom.rotation, "right");
  await flush();
  setUnauthorizedHandler(null);
  assert.equal(controller.pairing, true);
  assert.equal(controller.returnStep, "screen");
  assert.deepEqual(shown, [PAIR_SCREEN_ID]);
  assert.equal(timers.filter((timer) => timer.delay === SETUP_POLL_MS && timer.active).length, 1);

  const result = await controller.resumeAfterPairing();
  assert.deepEqual(result, { done: false, step: "screen" });
  assert.equal(controller.pairing, false);
  assert.deepEqual(JSON.parse(storage.getItem(PROGRESS_KEY)), ["screen"]);
});

test("while the number screen is open the existing poll watches for the setup ending", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  let calls = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") {
      calls += 1;
      if (calls === 1) return pairingRefusal();
      return jsonResponse(setupData({ done: true }));
    }
    return jsonResponse([]);
  };
  const { controller, done, timers } = makeController(dom, fetch, { storage });
  assert.deepEqual(await controller.load(), { done: false, pairing: true });
  controller.begin();
  const pollTimer = timers.find((timer) => timer.delay === SETUP_POLL_MS && timer.active);
  assert.ok(pollTimer);
  pollTimer.callback();
  await flush();
  assert.deepEqual(done, [true]);
  assert.equal(controller.active, false);
  assert.equal(controller.pairing, false);
  assert.equal(storage.values.has(PROGRESS_KEY), false);
});

test("a 401 without a known reason is not setup done in load or the poll", async () => {
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const dom = setupDom();
  const fetch = async () => ({
    ok: false,
    status: 401,
    json: async () => ({ detail: "Enter the PIN." }),
  });
  const { controller } = makeController(dom, fetch, { storage });
  await assert.rejects(controller.load());
  assert.equal(controller.active, false);
  assert.equal(controller.pairing, false);
  assert.equal(storage.values.has(PROGRESS_KEY), true);

  const pollDom = setupDom();
  let calls = 0;
  const pollFetch = async (url) => {
    if (url === "/api/setup") {
      calls += 1;
      if (calls === 1) return jsonResponse(setupData());
      return { ok: false, status: 401, json: async () => ({ detail: "Enter the PIN." }) };
    }
    return jsonResponse([]);
  };
  const made = makeController(pollDom, pollFetch);
  await made.controller.load();
  made.controller.begin();
  made.controller.onShown("screen");
  const pollTimer = made.timers.find((timer) => timer.delay === SETUP_POLL_MS && timer.active);
  assert.ok(pollTimer);
  pollTimer.callback();
  await flush();
  assert.deepEqual(made.done, []);
  assert.equal(made.controller.active, true);
  assert.equal(made.controller.pairing, false);
  assert.deepEqual(made.shown, []);
});

test("the number screen stops the player list refresh", async () => {
  const dom = setupDom();
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/players") return jsonResponse([]);
    return jsonResponse({});
  };
  const { controller, timers } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("players");
  await flush();
  const activeBefore = timers.filter((timer) => timer.active && timer.delay === PLAYERS_REFRESH_MS);
  assert.equal(activeBefore.length, 2);
  controller.requirePairing();
  const activeAfter = timers.filter((timer) => timer.active && timer.delay === PLAYERS_REFRESH_MS);
  assert.equal(activeAfter.length, 1);
  assert.equal(activeBefore.at(-1).active, false);
});

test("typing the number again does not bind a button twice", async () => {
  const dom = setupDom();
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const keyPuts = [];
  const fetch = async (url, options = {}) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/key" && options.method === "PUT") {
      keyPuts.push(options.body);
      return jsonResponse({});
    }
    return jsonResponse({});
  };
  const { controller } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.onShown("key");
  controller.begin();
  controller.requirePairing();
  const resumed = await controller.resumeAfterPairing();
  assert.deepEqual(resumed, { done: false, step: "key" });
  controller.begin();
  controller.onShown("key");
  dom.keyInput.value = "made-up-key";
  dom.keyButton.fire("click");
  await flush();
  await flush();
  assert.equal(keyPuts.length, 1);
});

test("a pairing 401 from the poll does not end setup and shows the number screen", async () => {
  const dom = setupDom();
  let calls = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") {
      calls += 1;
      if (calls === 1) return jsonResponse(setupData());
      return pairingRefusal();
    }
    return jsonResponse([]);
  };
  const { controller, done, shown, timers } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("screen");
  const pollTimer = timers.find((timer) => timer.delay === SETUP_POLL_MS && timer.active);
  assert.ok(pollTimer);
  pollTimer.callback();
  await flush();
  assert.deepEqual(done, []);
  assert.equal(controller.active, true);
  assert.equal(controller.pairing, true);
  assert.equal(controller.returnStep, "screen");
  assert.ok(shown.includes(PAIR_SCREEN_ID));
});
