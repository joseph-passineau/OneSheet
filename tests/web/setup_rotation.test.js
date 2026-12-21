import assert from "node:assert/strict";
import { test } from "node:test";

import { setUnauthorizedHandler } from "../../src/onesheet/web/static/elements.js";
import { PROGRESS_KEY } from "../../src/onesheet/web/static/setup_state.js";
import {
  choose,
  fakeStorage,
  flush,
  jsonResponse,
  makeController,
  setupData,
  setupDom,
} from "./setup_helpers.js";

function deferred() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

test("a pairing refusal after tapping upright keeps the number screen and the same step", async () => {
  const dom = setupDom();
  const storage = fakeStorage();
  const answer = deferred();
  let saves = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData({ rotation: "left" }));
    if (url === "/api/settings/screen") {
      saves += 1;
      return answer.promise;
    }
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.begin();
  controller.onShown("screen");
  setUnauthorizedHandler(() => controller.requirePairing());
  choose(dom.rotation, "right");
  await flush();
  dom.screenNext.fire("click");
  await flush();
  assert.equal(saves, 1);
  answer.resolve({
    ok: false,
    status: 401,
    json: async () => ({ detail: "Enter the PIN.", reason: "pairing" }),
  });
  await flush();
  await flush();
  setUnauthorizedHandler(null);
  assert.deepEqual(shown, ["setup-pair"]);
  assert.equal(controller.pairing, true);
  assert.equal(controller.returnStep, "screen");
  assert.equal(storage.values.has(PROGRESS_KEY), false);
  assert.equal(dom.screenError.hidden, true);

  const resumed = await controller.resumeAfterPairing();
  assert.deepEqual(resumed, { done: false, step: "screen" });
  assert.equal(dom.rotation.find((input) => input.value === "left").checked, true);
  assert.equal(dom.rotation.find((input) => input.value === "right").checked, false);
});

test("another rotation error after tapping upright stays on the step and can be retried", async () => {
  const dom = setupDom();
  const storage = fakeStorage();
  const first = deferred();
  let saves = 0;
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/settings/screen") {
      saves += 1;
      if (saves === 1) return first.promise;
      return jsonResponse({});
    }
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch, { storage });
  await controller.load();
  controller.begin();
  controller.onShown("screen");
  choose(dom.rotation, "right");
  await flush();
  dom.screenNext.fire("click");
  await flush();
  first.resolve({ ok: false, status: 500, json: async () => ({ detail: "Could not save." }) });
  await flush();
  await flush();
  assert.deepEqual(shown, []);
  assert.equal(dom.screenError.hidden, false);
  assert.equal(dom.screenError.textContent, "Could not save.");
  assert.equal(storage.values.has(PROGRESS_KEY), false);

  dom.screenNext.fire("click");
  await flush();
  await flush();
  assert.equal(saves, 2);
  assert.equal(dom.screenError.hidden, true);
  assert.deepEqual(shown, ["setup-key"]);
  assert.deepEqual(JSON.parse(storage.getItem(PROGRESS_KEY)), ["screen"]);
});

test("after a refused rotation and the new number, one tap goes on", async () => {
  const dom = setupDom();
  let refused = true;
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/settings/screen" && refused) {
      return { ok: false, status: 401, json: async () => ({ reason: "pairing" }) };
    }
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch, { storage: fakeStorage() });
  await controller.load();
  controller.begin();
  controller.onShown("screen");
  setUnauthorizedHandler(() => controller.requirePairing());
  choose(dom.rotation, "right");
  await flush();
  await flush();
  setUnauthorizedHandler(null);
  assert.deepEqual(shown, ["setup-pair"]);

  refused = false;
  const resumed = await controller.resumeAfterPairing();
  controller.begin();
  controller.onShown(resumed.step);
  dom.screenNext.fire("click");
  await flush();
  await flush();
  assert.deepEqual(shown, ["setup-pair", "setup-key"]);
});
