import assert from "node:assert/strict";
import { test } from "node:test";

import { requestSettings } from "../../src/onesheet/web/static/settings.js";
import { PROGRESS_KEY } from "../../src/onesheet/web/static/setup_state.js";
import {
  activePoll,
  buildCompanionDom,
  createApi,
  MADE_UP_KEY,
  MADE_UP_NUMBER,
  SPACED_NUMBER,
} from "./companion_helpers.js";
import { fakeStorage, flush } from "./setup_helpers.js";

function installGlobals(dom, api) {
  globalThis.window = dom.window;
  globalThis.document = dom.document;
  globalThis.EventSource = dom.FakeEventSource;
  globalThis.fetch = api.fetchMock;
}

async function settle() {
  await flush();
  await flush();
  await flush();
}

async function assertInitialPairScreen(dom) {
  assert.equal(dom.window.location.hash, "#setup-pair");
  assert.equal(dom.sections["setup-pair"].hidden, false);
  assert.equal(dom.sections.now.hidden, true);
  assert.equal(dom.tabs.hidden, true);
  assert.ok(activePoll(dom.timers));
}

async function wrongThenRightNumber(dom, api) {
  dom.pairInput.value = "000000";
  dom.pairButton.fire("click");
  await settle();
  assert.deepEqual(api.state.pairingBodies.at(-1), { number: "000000" });
  assert.equal(dom.pairInput.value, "");
  assert.equal(dom.pairError.hidden, false);
  assert.equal(dom.pairError.textContent, "Wrong number. Look at the display.");
  api.state.failSetupOnce = true;
  dom.pairInput.value = SPACED_NUMBER;
  dom.pairButton.fire("click");
  await settle();
  assert.equal(dom.window.location.hash, "#setup-pair");
  assert.equal(dom.sections["setup-pair"].hidden, false);
  assert.equal(dom.tabs.hidden, true);
  assert.equal(dom.pairError.hidden, false);
  assert.equal(dom.pairError.textContent, "Could not continue. Try again.");
  dom.pairInput.value = SPACED_NUMBER;
  dom.pairButton.fire("click");
  await settle();
  assert.deepEqual(api.state.pairingBodies.at(-1), { number: SPACED_NUMBER });
  assert.equal(dom.window.location.hash, "#setup-screen");
  assert.equal(dom.sections["setup-pair"].hidden, true);
  assert.equal(dom.sections["setup-screen"].hidden, false);
  assert.equal(
    dom.sections["setup-screen"].querySelector(".setup-step").textContent,
    "Step 1 of 5",
  );
}

async function toKeyStepAndRestart(dom, api) {
  dom.screenNext.fire("click");
  await settle();
  assert.equal(dom.window.location.hash, "#setup-key");
  assert.equal(dom.sections["setup-key"].querySelector(".setup-step").textContent, "Step 2 of 5");
  api.state.keyRefused = true;
  dom.keyInput.value = MADE_UP_KEY;
  dom.keyButton.fire("click");
  await settle();
  assert.equal(dom.window.location.hash, "#setup-pair");
  assert.equal(dom.sections["setup-pair"].hidden, false);
  assert.equal(dom.keyError.hidden, true);
  assert.deepEqual(JSON.parse(dom.window.sessionStorage.getItem(PROGRESS_KEY)), ["screen"]);
  dom.pairInput.value = SPACED_NUMBER;
  dom.pairButton.fire("click");
  await settle();
  assert.equal(dom.window.location.hash, "#setup-key");
  assert.equal(dom.sections["setup-key"].hidden, false);
  assert.equal(dom.sections["setup-screen"].hidden, true);
  assert.deepEqual(JSON.parse(dom.window.sessionStorage.getItem(PROGRESS_KEY)), ["screen"]);
}

async function pollToDisplayTab(dom, api) {
  dom.keyButton.fire("click");
  await settle();
  assert.equal(dom.window.location.hash, "#setup-pair");
  api.state.setupDone = true;
  const poll = activePoll(dom.timers);
  assert.ok(poll);
  poll.active = false;
  poll.callback();
  await settle();
  assert.equal(dom.window.location.hash, "#now");
  assert.equal(dom.sections.now.hidden, false);
  assert.equal(dom.sections["setup-pair"].hidden, true);
  assert.equal(dom.tabs.hidden, false);
}

async function pinReasonOpensPinScreen(dom) {
  await assert.rejects(requestSettings());
  await settle();
  assert.equal(dom.window.location.hash, "#pin");
  assert.equal(dom.sections.pin.hidden, false);
  assert.equal(dom.pinInput.value, "");
}

test("the phone pairs before setup, resumes the same step after a restart and polls for the end", async () => {
  const dom = buildCompanionDom(fakeStorage());
  const api = createApi();
  installGlobals(dom, api);
  await import("../../src/onesheet/web/static/companion.js");
  await settle();
  await assertInitialPairScreen(dom);
  await wrongThenRightNumber(dom, api);
  await toKeyStepAndRestart(dom, api);
  await pollToDisplayTab(dom, api);
  await pinReasonOpensPinScreen(dom);
  assert.ok(api.state.setupCalls >= 2);
  assert.equal(MADE_UP_KEY, "made-up-key");
  assert.equal(MADE_UP_NUMBER, "482915");
});
