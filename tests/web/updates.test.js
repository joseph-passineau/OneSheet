import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createUpdatesScreen,
  INSTALLING_TEXT,
  RESTARTING_TEXT,
  UPDATES_INSTALL_ERROR,
} from "../../src/onesheet/web/static/settings_updates.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function updatesDom() {
  const companion = element("companion");
  const check = element("button updates-check", "button", "Look for a new version");
  check.hidden = true;
  const available = element("updates-available");
  available.hidden = true;
  const heading = element("updates-available-heading", "h2");
  const notes = element("updates-available-notes", "p");
  const install = element("button updates-install", "button");
  available.append(heading, notes, install);
  const progress = element("updates-progress", "p");
  progress.hidden = true;
  const result = element("updates-result", "p");
  result.hidden = true;
  const error = element("error updates-error", "p");
  error.hidden = true;
  companion.append(check, available, progress, result, error);
  return { companion, check, available, heading, notes, install, progress, result, error };
}

function makeScreen(dom, fetchImpl, options = {}) {
  const pending = [];
  const reloads = [];
  const screen = createUpdatesScreen({
    companion: dom.companion,
    errorElement: dom.error,
    fetchImpl,
    schedule: (callback, delay) => {
      pending.push({ callback, delay });
      return pending.length;
    },
    cancel: () => {},
    reload: () => reloads.push(true),
    pageVersion: "1.0.0",
    ...options,
  });
  async function runNextPoll() {
    const next = pending.shift();
    assert.ok(next, "a poll was scheduled");
    next.callback();
    await flush();
    await flush();
  }
  return { screen, pending, reloads, runNextPoll };
}

test("outside an installed OneSheet the page only hides everything but the version", async () => {
  const dom = updatesDom();
  const { screen } = makeScreen(dom, async () =>
    jsonResponse({ version: "1.0.0", installed: false, result: null, busy: false }),
  );
  await screen.load();
  assert.equal(dom.check.hidden, true);
  assert.equal(dom.available.hidden, true);
  assert.equal(dom.progress.hidden, true);
  assert.equal(dom.result.hidden, true);
});

test("an installed page shows the look button and a saved result", async () => {
  const dom = updatesDom();
  const { screen } = makeScreen(dom, async () =>
    jsonResponse({
      version: "1.0.0",
      installed: true,
      result: "Updated to 1.1.0.",
      busy: false,
    }),
  );
  await screen.load();
  assert.equal(dom.check.hidden, false);
  assert.equal(dom.result.hidden, false);
  assert.equal(dom.result.textContent, "Updated to 1.1.0.");
});

test("looking for a version shows its number, notes as text and the install button", async () => {
  const dom = updatesDom();
  const notes = "The classic marquee is here.\n<b>not HTML</b>";
  let mode = "available";
  const { screen } = makeScreen(dom, async (url) => {
    if (url === "/api/updates") {
      return jsonResponse({ version: "1.0.0", installed: true, busy: false });
    }
    assert.equal(url, "/api/updates/check");
    if (mode === "available") {
      return jsonResponse({
        result: null,
        available: { version: "1.1.0", notes },
      });
    }
    return jsonResponse({ result: "You have the latest version.", available: null });
  });
  await screen.load();
  dom.check.fire("click");
  await flush();
  await flush();
  assert.equal(dom.available.hidden, false);
  assert.equal(dom.heading.textContent, "Version 1.1.0 is available");
  assert.equal(dom.notes.textContent, notes);
  assert.equal(dom.install.textContent, "Install version 1.1.0");
  mode = "latest";
  dom.check.fire("click");
  await flush();
  await flush();
  assert.equal(dom.available.hidden, true);
  assert.equal(dom.result.textContent, "You have the latest version.");
});

test("install shows installing, then the result from the service", async () => {
  const dom = updatesDom();
  let phase = "loaded";
  const { screen, pending, runNextPoll } = makeScreen(dom, async (url, options) => {
    if (url === "/api/updates/check") {
      return jsonResponse({
        result: null,
        available: { version: "1.1.0", notes: "New notes." },
      });
    }
    if (url === "/api/updates/install") {
      assert.equal(options.method, "POST");
      phase = "installing";
      return jsonResponse({});
    }
    if (phase === "loaded") {
      return jsonResponse({ version: "1.0.0", installed: true, busy: false });
    }
    if (phase === "poll") {
      return jsonResponse({
        version: "1.0.0",
        installed: true,
        result: "Updated to 1.1.0.",
        busy: false,
      });
    }
    return jsonResponse({ version: "1.0.0", installed: true, busy: true });
  });
  await screen.load();
  dom.check.fire("click");
  await flush();
  await flush();
  dom.install.fire("click");
  await flush();
  await flush();
  assert.equal(dom.progress.textContent, INSTALLING_TEXT);
  assert.equal(dom.progress.hidden, false);
  assert.ok(pending.length >= 1);
  phase = "poll";
  await runNextPoll();
  assert.equal(dom.progress.hidden, true);
  assert.equal(dom.result.textContent, "Updated to 1.1.0.");
  assert.equal(dom.result.hidden, false);
});

test("lost connection shows restarting without an error and reloads for the new version", async () => {
  const dom = updatesDom();
  let phase = "load";
  const { screen, pending, reloads, runNextPoll } = makeScreen(dom, async (url) => {
    if (url === "/api/updates/check") {
      return jsonResponse({
        result: null,
        available: { version: "1.1.0", notes: "Notes." },
      });
    }
    if (url === "/api/updates/install") return jsonResponse({});
    if (phase === "load") {
      return jsonResponse({ version: "1.0.0", installed: true, busy: false });
    }
    if (phase === "lost") throw new Error("connection lost");
    return jsonResponse({ version: "1.1.0", installed: true, busy: true });
  });
  await screen.load();
  phase = "lost";
  dom.check.fire("click");
  await flush();
  await flush();
  dom.install.fire("click");
  await flush();
  await flush();
  assert.ok(pending.length >= 1);
  const next = pending.shift();
  next.callback();
  await flush();
  await flush();
  assert.equal(dom.progress.textContent, RESTARTING_TEXT);
  assert.equal(dom.error.hidden, true);
  phase = "new";
  await runNextPoll();
  assert.deepEqual(reloads, [true]);
});

test("install waits sixty empty polls before saying the updater did not start", async () => {
  const dom = updatesDom();
  const { screen, runNextPoll } = makeScreen(dom, async (url) => {
    if (url === "/api/updates/check") {
      return jsonResponse({ available: { version: "1.1.0", notes: "Notes." } });
    }
    if (url === "/api/updates/install") return jsonResponse({});
    return jsonResponse({ version: "1.0.0", installed: true, busy: false, result: null });
  });
  await screen.load();
  dom.check.fire("click");
  await flush();
  await flush();
  dom.install.fire("click");
  await flush();
  await flush();
  for (let poll = 0; poll < 59; poll += 1) {
    await runNextPoll();
    assert.equal(dom.error.hidden, true);
    assert.equal(dom.progress.textContent, INSTALLING_TEXT);
  }
  await runNextPoll();
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, UPDATES_INSTALL_ERROR);
});

test("install reports when the service could not be started", async () => {
  const dom = updatesDom();
  const { screen } = makeScreen(dom, async (url) => {
    if (url === "/api/updates/check") {
      return jsonResponse({ available: { version: "1.1.0", notes: "Notes." } });
    }
    if (url === "/api/updates/install") {
      return {
        ok: false,
        status: 500,
        json: async () => ({ detail: "The update could not start. Try again." }),
      };
    }
    return jsonResponse({ version: "1.0.0", installed: true, busy: false });
  });
  await screen.load();
  dom.check.fire("click");
  await flush();
  await flush();
  dom.install.fire("click");
  await flush();
  await flush();
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, "The update could not start. Try again.");
});
