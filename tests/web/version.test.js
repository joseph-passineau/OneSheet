import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  createVersionGuard,
  VERSION_ATTEMPT_KEY,
  VERSION_RETRY_MS,
} from "../../src/onesheet/web/static/connection.js";

function fakeStorage() {
  const values = new Map();
  return {
    getItem: (key) => (values.has(key) ? values.get(key) : null),
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  };
}

function makeGuard(options = {}) {
  const reloads = [];
  const scheduled = [];
  const storage = options.storage ?? fakeStorage();
  let now = options.now ?? 1000;
  const guard = createVersionGuard({
    pageVersion: "1.0.0",
    storage,
    reload: () => reloads.push(now),
    now: () => now,
    schedule: (callback, delay) => scheduled.push({ callback, delay }),
    editing: options.editing ?? (() => false),
  });
  return {
    guard,
    reloads,
    scheduled,
    storage,
    get now() {
      return now;
    },
    advance(value) {
      now += value;
    },
  };
}

test("a matching version renders and a new version reloads once", () => {
  const { guard, reloads, storage } = makeGuard();
  assert.equal(guard.check({ version: "1.0.0" }), false);
  assert.equal(guard.check({ version: "1.1.0" }), true);
  assert.equal(guard.check({ version: "1.1.0" }), true);
  assert.deepEqual(reloads, [1000]);
  assert.equal(
    storage.getItem(VERSION_ATTEMPT_KEY),
    JSON.stringify({ version: "1.1.0", at: 1000 }),
  );
});

test("after reloading, the same version waits ten minutes before trying again", () => {
  const storage = fakeStorage();
  const first = makeGuard({ storage, now: 1000 });
  first.guard.check({ version: "1.1.0" });
  assert.equal(first.reloads.length, 1);

  const second = makeGuard({ storage, now: 1000 });
  assert.equal(second.guard.check({ version: "1.1.0" }), true);
  assert.deepEqual(second.reloads, []);
  assert.equal(second.scheduled.length, 1);
  assert.equal(second.scheduled[0].delay, VERSION_RETRY_MS);

  second.advance(VERSION_RETRY_MS);
  second.scheduled[0].callback();
  assert.deepEqual(second.reloads, [1000 + VERSION_RETRY_MS]);
});

test("a matching version clears the old attempt", () => {
  const { guard, storage } = makeGuard();
  guard.check({ version: "1.1.0" });
  assert.ok(storage.getItem(VERSION_ATTEMPT_KEY));
  assert.equal(guard.check({ version: "1.0.0" }), false);
  assert.equal(storage.getItem(VERSION_ATTEMPT_KEY), null);
});

for (const [page, renderCall] of [
  ["display.js", "controller.accept(view);"],
  ["companion.js", "nowScreen.renderNow(view);"],
]) {
  test(`${page} checks every content view with the page version guard`, () => {
    const source = readFileSync(`src/onesheet/web/static/${page}`, "utf8");
    assert.ok(source.includes("pageVersion: readPageVersion()"));
    assert.ok(source.includes("reload: () => window.location.reload()"));
    const guarded = new RegExp(
      `if \\(versionGuard\\.check\\(view\\)\\) return;\\s*${renderCall.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`,
    );
    assert.match(source, guarded);
  });
}

test("the companion waits while a field is being filled in until it is left", () => {
  let editing = true;
  const { guard, reloads, storage } = makeGuard({ editing: () => editing });
  assert.equal(guard.check({ version: "1.1.0" }), true);
  assert.deepEqual(reloads, []);
  assert.equal(storage.getItem(VERSION_ATTEMPT_KEY), null);

  editing = false;
  guard.leaveField();
  assert.deepEqual(reloads, [1000]);
});
