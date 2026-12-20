import assert from "node:assert/strict";
import { test } from "node:test";

import { CHECKING_TEXT, KEY_BUTTON_TEXT } from "../../src/onesheet/web/static/setup_context.js";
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

test("setup loads saved values without filling the key and hides tabs on another address", async () => {
  const dom = setupDom();
  const fetch = async (url) => {
    if (url === "/api/setup") {
      return jsonResponse(
        setupData({
          has_key: true,
          rotation: "left",
          language: "fr-CA",
          rating_limit: "R",
        }),
      );
    }
    return jsonResponse([]);
  };
  const { controller } = makeController(dom, fetch);
  const result = await controller.load();
  assert.deepEqual(result, { done: false, step: "screen" });
  assert.equal(dom.rotation.find((input) => input.value === "left").checked, true);
  assert.equal(dom.language.find((input) => input.value === "fr-CA").checked, true);
  assert.equal(dom.rating.find((input) => input.value === "R").checked, true);
  assert.equal(dom.keyInput.value, "");
  controller.begin();
  assert.equal(dom.tabs.hidden, true);
  assert.deepEqual(controller.resolveScreen("now"), {
    step: "screen",
    screenId: "setup-screen",
  });
  assert.deepEqual(controller.resolveScreen("settings"), {
    step: "screen",
    screenId: "setup-screen",
  });
});

test("a key from the environment skips the key step and numbers four steps", async () => {
  const dom = setupDom();
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const fetch = async (url) => {
    if (url === "/api/setup") {
      return jsonResponse(setupData({ key_from_environment: true, has_key: true }));
    }
    return jsonResponse([]);
  };
  const { controller, shown } = makeController(dom, fetch, { storage });
  const result = await controller.load();
  assert.deepEqual(result, { done: false, step: "language" });
  controller.begin();
  assert.equal(dom.sections.screen.querySelector(".setup-step").textContent, "Step 1 of 4");
  assert.equal(dom.sections.language.querySelector(".setup-step").textContent, "Step 2 of 4");
  assert.equal(dom.sections.rating.querySelector(".setup-step").textContent, "Step 3 of 4");
  assert.equal(dom.sections.players.querySelector(".setup-step").textContent, "Step 4 of 4");
  assert.equal(dom.sections.language.querySelector(".setup-back").href, "#setup-screen");
  assert.deepEqual(controller.resolveScreen("setup-key"), {
    step: "language",
    screenId: "setup-language",
  });
  storage.values.set(PROGRESS_KEY, JSON.stringify([]));
  controller.completed = [];
  controller.currentStep = "screen";
  dom.screenNext.fire("click");
  await flush();
  assert.deepEqual(shown, ["setup-language"]);
});

function savingFetch(calls) {
  return async (url, options = {}) => {
    calls.push({ url, method: options.method ?? "GET", body: options.body });
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/settings" && (options.method ?? "GET") === "GET") {
      return jsonResponse({
        values: {
          idle: {
            kinds: ["coming-soon"],
            rating_limit: "PG",
            time_per_poster_seconds: 60,
          },
        },
      });
    }
    return jsonResponse({});
  };
}

async function openSetup(calls) {
  const dom = setupDom();
  const made = makeController(dom, savingFetch(calls));
  await made.controller.load();
  made.controller.begin();
  return { dom, ...made };
}

test("rotation applies at each tap and screen buttons keep the choice", async () => {
  const calls = [];
  const { dom, controller, shown } = await openSetup(calls);
  controller.onShown("screen");
  choose(dom.rotation, "right");
  await flush();
  assert.deepEqual(
    calls.filter((call) => call.method === "PUT").map((call) => [call.url, call.body]),
    [["/api/settings/screen", JSON.stringify({ rotation: "right" })]],
  );
  dom.screenNext.fire("click");
  await flush();
  assert.deepEqual(shown, ["setup-key"]);
  dom.keyInput.value = "made-up-key";
  dom.keyButton.fire("click");
  await flush();
  assert.deepEqual(shown, ["setup-key", "setup-language"]);
});

test("the upright button tries saving the chosen direction again after a failure", async () => {
  const dom = setupDom();
  const screenPuts = [];
  let fail = true;
  const fetch = async (url, options = {}) => {
    if (url === "/api/setup") return jsonResponse(setupData());
    if (url === "/api/settings/screen") {
      screenPuts.push(JSON.parse(options.body));
      if (fail) {
        return { ok: false, status: 500, json: async () => ({ detail: "Could not save." }) };
      }
      return jsonResponse({});
    }
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  choose(dom.rotation, "right");
  await flush();
  assert.equal(dom.screenError.hidden, false);
  assert.equal(screenPuts.length, 1);
  fail = false;
  dom.screenNext.fire("click");
  await flush();
  assert.deepEqual(screenPuts, [{ rotation: "right" }, { rotation: "right" }]);
  assert.equal(dom.screenError.hidden, true);
  assert.deepEqual(shown, ["setup-key"]);
});

test("language and rating save when left with their main button", async () => {
  const calls = [];
  const { dom, controller, shown } = await openSetup(calls);
  controller.onShown("language");
  choose(dom.language, "fr-CA");
  await flush();
  assert.equal(calls.filter((call) => call.method === "PUT").length, 0);
  dom.languageNext.fire("click");
  await flush();
  assert.deepEqual(shown, ["setup-rating"]);
  assert.ok(
    calls.some(
      (call) =>
        call.url === "/api/settings/language" && call.body === JSON.stringify({ posters: "fr-CA" }),
    ),
  );
  choose(dom.rating, "R");
  dom.ratingNext.fire("click");
  await flush();
  const idlePut = calls.find((call) => call.url === "/api/settings/idle" && call.method === "PUT");
  assert.deepEqual(JSON.parse(idlePut.body), {
    kinds: ["coming-soon"],
    rating_limit: "R",
    time_per_poster_seconds: 60,
  });
});

test("checking the key disables the button and never fills the field with the saved key", async () => {
  let resolveKey;
  const keyRequest = new Promise((resolve) => {
    resolveKey = resolve;
  });
  const dom = setupDom();
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen"]) });
  const fetch = async (url, options = {}) => {
    if (url === "/api/setup") return jsonResponse(setupData({ has_key: true }));
    if (url === "/api/key") {
      assert.deepEqual(JSON.parse(options.body), { key: "made-up-typed-key" });
      return keyRequest;
    }
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch, { storage });
  const result = await controller.load();
  assert.equal(result.step, "key");
  assert.equal(dom.keyInput.value, "");
  controller.begin();
  dom.keyInput.value = "made-up-typed-key";
  dom.keyButton.fire("click");
  assert.equal(dom.keyButton.disabled, true);
  assert.equal(dom.keyButton.textContent, CHECKING_TEXT);
  await flush();
  resolveKey(jsonResponse({}));
  await flush();
  assert.equal(dom.keyInput.value, "");
  assert.equal(dom.keyButton.disabled, false);
  assert.equal(dom.keyButton.textContent, KEY_BUTTON_TEXT);
  assert.deepEqual(shown, ["setup-language"]);
});

test("a reload continues at the first step without a saved answer and Back keeps progress", async () => {
  const dom = setupDom();
  const storage = fakeStorage({ [PROGRESS_KEY]: JSON.stringify(["screen", "key"]) });
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData({ rotation: "half" }));
    return jsonResponse([]);
  };
  const { controller } = makeController(dom, fetch, { storage });
  const result = await controller.load();
  assert.deepEqual(result, { done: false, step: "language" });
  assert.equal(dom.rotation.find((input) => input.value === "half").checked, true);
  assert.deepEqual(controller.resolveScreen("setup-key"), {
    step: "key",
    screenId: "setup-key",
  });
  assert.deepEqual(JSON.parse(storage.getItem(PROGRESS_KEY)), ["screen", "key"]);
});

test("going back to a saved key step does not ask for the key again", async () => {
  let keyPuts = 0;
  const dom = setupDom();
  const fetch = async (url) => {
    if (url === "/api/setup") return jsonResponse(setupData({ has_key: true }));
    if (url === "/api/key") keyPuts += 1;
    return jsonResponse({});
  };
  const { controller, shown } = makeController(dom, fetch);
  await controller.load();
  controller.begin();
  controller.onShown("key");
  dom.keyInput.value = "";
  dom.keyButton.fire("click");
  await flush();
  assert.equal(keyPuts, 0);
  assert.equal(dom.keyInput.value, "");
  assert.deepEqual(shown, ["setup-language"]);
});

test("playing and refresh constants follow the plan", () => {
  assert.equal(PLAYERS_REFRESH_MS, 3000);
  assert.equal(SETUP_POLL_MS, 3000);
});
