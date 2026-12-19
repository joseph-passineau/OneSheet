import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createAccessSettingsScreen,
  KEY_ENVIRONMENT_TEXT,
  PIN_FORMAT_ERROR,
} from "../../src/onesheet/web/static/settings_access.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function addNode(companion, className, tag = "div", text = "") {
  const node = element(className, tag, text);
  companion.append(node);
  return node;
}

function addErrors(companion) {
  const error = addNode(companion, "error access-error", "p");
  const languageError = addNode(companion, "error access-language-error", "p");
  const pinError = addNode(companion, "error access-pin-error", "p");
  const keyError = addNode(companion, "error access-key-error", "p");
  const pinSaved = addNode(companion, "hint access-pin-saved", "p");
  const keySaved = addNode(companion, "hint access-key-saved", "p");
  for (const elementNode of [error, languageError, pinError, keyError, pinSaved, keySaved]) {
    elementNode.hidden = true;
  }
  return { error, languageError, pinError, keyError, pinSaved, keySaved };
}

function accessDom() {
  const companion = element("companion");
  const language = addNode(companion, "access-language", "select");
  language.value = "en-CA";
  const errors = addErrors(companion);
  const pinOn = addNode(companion, "access-pin-on", "input");
  const pinField = addNode(companion, "field access-pin-field", "label");
  const pinInput = addNode(companion, "access-pin", "input");
  const pinSave = addNode(companion, "button access-pin-save", "button", "Save the PIN");
  const keyField = addNode(companion, "field access-key-field", "label");
  const keyInput = addNode(companion, "access-key", "input");
  const keyEnvironment = addNode(companion, "access-key-environment", "p", KEY_ENVIRONMENT_TEXT);
  const keySave = addNode(
    companion,
    "button access-key-save",
    "button",
    "Check and save the new key",
  );
  pinField.hidden = true;
  pinSave.hidden = true;
  keyEnvironment.hidden = true;
  return {
    companion,
    language,
    ...errors,
    pinOn,
    pinField,
    pinInput,
    pinSave,
    keyField,
    keyInput,
    keyEnvironment,
    keySave,
  };
}

function settingsBody(overrides = {}) {
  return {
    values: {
      language: { posters: "en-CA" },
      access: { has_pin: false, has_key: false, key_from_environment: false },
      ...overrides,
    },
  };
}

function installDocument() {
  globalThis.document = { createElement: (tag) => element("", tag) };
}

test("access loads language, PIN state, saved key placeholder and empty key field", async () => {
  installDocument();
  const dom = accessDom();
  globalThis.fetch = async () =>
    jsonResponse(
      settingsBody({
        language: { posters: "fr-CA" },
        access: { has_pin: true, has_key: true, key_from_environment: false },
      }),
    );
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  assert.equal(dom.language.value, "fr-CA");
  assert.equal(dom.pinOn.checked, true);
  assert.equal(dom.pinField.hidden, false);
  assert.equal(dom.pinSave.hidden, false);
  assert.equal(dom.keyField.hidden, false);
  assert.equal(dom.keySave.hidden, false);
  assert.equal(dom.keyEnvironment.hidden, true);
  assert.equal(dom.keyInput.value, "");
  assert.equal(dom.keyInput.placeholder, "A key is saved");
});

test("a key from the environment replaces the field and its button", async () => {
  installDocument();
  const dom = accessDom();
  globalThis.fetch = async () =>
    jsonResponse(
      settingsBody({
        access: { has_pin: false, has_key: true, key_from_environment: true },
      }),
    );
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  assert.equal(dom.keyField.hidden, true);
  assert.equal(dom.keySave.hidden, true);
  assert.equal(dom.keyEnvironment.hidden, false);
  assert.equal(dom.keyEnvironment.textContent, KEY_ENVIRONMENT_TEXT);
  assert.equal(KEY_ENVIRONMENT_TEXT, "This key comes from the computer's environment.");
  assert.equal(dom.keyInput.value, "");
});

test("ticking shows the PIN fields and unticking removes the PIN at once", async () => {
  installDocument();
  const dom = accessDom();
  const calls = [];
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") {
      return jsonResponse(
        settingsBody({
          access: { has_pin: true, has_key: false, key_from_environment: false },
        }),
      );
    }
    calls.push({ url, body: JSON.parse(options.body) });
    return jsonResponse({});
  };
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  dom.pinOn.checked = false;
  dom.companion.fire("change", { target: dom.pinOn });
  await flush();
  assert.deepEqual(calls, [{ url: "/api/pin", body: { pin: null } }]);
  assert.equal(dom.pinField.hidden, true);
  assert.equal(dom.pinSave.hidden, true);

  dom.pinOn.checked = true;
  dom.companion.fire("change", { target: dom.pinOn });
  assert.equal(dom.pinField.hidden, false);
  assert.equal(dom.pinSave.hidden, false);
  assert.equal(calls.length, 1);
});

test("saving a PIN checks four to six digits and clears the field", async () => {
  installDocument();
  const dom = accessDom();
  const calls = [];
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") return jsonResponse(settingsBody());
    calls.push({ url, body: JSON.parse(options.body) });
    return jsonResponse({});
  };
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  dom.pinInput.value = "12";
  dom.pinSave.fire("click");
  await flush();
  assert.equal(calls.length, 0);
  assert.equal(dom.pinError.hidden, false);
  assert.equal(dom.pinError.textContent, PIN_FORMAT_ERROR);

  dom.pinInput.value = "7391";
  dom.pinSave.fire("click");
  await flush();
  assert.deepEqual(calls, [{ url: "/api/pin", body: { pin: "7391" } }]);
  assert.equal(dom.pinInput.value, "");
  assert.equal(dom.pinError.hidden, true);
});

test("saving the PIN or key says so under its button", async () => {
  installDocument();
  const dom = accessDom();
  globalThis.fetch = async (_url, options = {}) => {
    if ((options.method ?? "GET") === "GET") return jsonResponse(settingsBody());
    return jsonResponse({});
  };
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  dom.pinInput.value = "7391";
  dom.pinSave.fire("click");
  await flush();
  assert.equal(dom.pinSaved.hidden, false);
  assert.equal(dom.pinSaved.textContent, "PIN saved.");
  dom.keyInput.value = "made-up-key";
  dom.keySave.fire("click");
  await flush();
  assert.equal(dom.keySaved.hidden, false);
  assert.equal(dom.keySaved.textContent, "Key saved.");
});

test("saving a new key sends it once and shows the refusal sentence", async () => {
  installDocument();
  const dom = accessDom();
  const calls = [];
  let refuse = false;
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") return jsonResponse(settingsBody());
    calls.push({ url, body: JSON.parse(options.body) });
    if (refuse) {
      return {
        ok: false,
        status: 422,
        json: async () => ({ detail: "TMDB refused this key. Copy it again." }),
      };
    }
    return jsonResponse({});
  };
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  dom.keyInput.value = "made-up-key";
  dom.keySave.fire("click");
  await flush();
  assert.deepEqual(calls, [{ url: "/api/key", body: { key: "made-up-key" } }]);
  assert.equal(dom.keyInput.value, "");
  assert.equal(dom.keyInput.placeholder, "A key is saved");

  refuse = true;
  dom.keyInput.value = "made-up-other";
  dom.keySave.fire("click");
  await flush();
  assert.equal(dom.keyError.hidden, false);
  assert.equal(dom.keyError.textContent, "TMDB refused this key. Copy it again.");
  assert.equal(dom.keySave.textContent, "Check and save the new key");
});

test("changing the poster language uses the change controller", async () => {
  installDocument();
  const dom = accessDom();
  const puts = [];
  let fail = false;
  globalThis.fetch = async (url, options = {}) => {
    if ((options.method ?? "GET") === "GET") return jsonResponse(settingsBody());
    puts.push({ url, body: JSON.parse(options.body) });
    if (fail) return { ok: false, status: 500, json: async () => ({ detail: "Could not save." }) };
    return jsonResponse({});
  };
  const screen = createAccessSettingsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  dom.language.value = "fr-CA";
  dom.companion.fire("change", { target: dom.language });
  await flush();
  assert.deepEqual(puts, [{ url: "/api/settings/language", body: { posters: "fr-CA" } }]);
  fail = true;
  dom.language.value = "en-CA";
  dom.companion.fire("change", { target: dom.language });
  await flush();
  assert.equal(dom.language.value, "fr-CA");
  assert.equal(dom.languageError.hidden, false);
});
