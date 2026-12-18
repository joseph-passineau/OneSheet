import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createSearchController,
  MIN_SEARCH_LENGTH,
  SEARCH_DELAY_MS,
} from "../../src/onesheet/web/static/search.js";

function fakeScheduler() {
  let nextId = 1;
  const tasks = new Map();
  return {
    tasks,
    schedule(callback, delay) {
      const id = nextId;
      nextId += 1;
      tasks.set(id, { callback, delay });
      return id;
    },
    cancel(id) {
      tasks.delete(id);
    },
    run(id) {
      const task = tasks.get(id);
      tasks.delete(id);
      task.callback();
    },
  };
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function setup(search) {
  const scheduler = fakeScheduler();
  const events = { results: [], errors: [], cleared: 0 };
  const controller = createSearchController({
    search,
    onResults: (results, term) => events.results.push({ results, term }),
    onError: (error, term) => events.errors.push({ error, term }),
    onClear: () => {
      events.cleared += 1;
    },
    schedule: scheduler.schedule,
    cancel: scheduler.cancel,
  });
  return { scheduler, events, controller };
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
}

test("search waits 300ms after the last key and starts from two characters", async () => {
  const calls = [];
  const { scheduler, events, controller } = setup(async (term) => {
    calls.push(term);
    return [{ name: "Night Express", meta: "Movie · 2019" }];
  });
  controller.input("n");
  assert.equal(scheduler.tasks.size, 0);
  assert.equal(calls.length, 0);
  controller.input("n");
  assert.equal(MIN_SEARCH_LENGTH, 2);
  controller.input("ni");
  assert.equal(scheduler.tasks.size, 1);
  const [task] = [...scheduler.tasks.values()];
  assert.equal(task.delay, SEARCH_DELAY_MS);
  assert.equal(SEARCH_DELAY_MS, 300);
  const [id] = [...scheduler.tasks.keys()];
  scheduler.run(id);
  await flush();
  assert.deepEqual(calls, ["ni"]);
  assert.deepEqual(events.results, [
    { results: [{ name: "Night Express", meta: "Movie · 2019" }], term: "ni" },
  ]);
});

test("typing again cancels the old timer and waits from the new key", async () => {
  const calls = [];
  const { scheduler, controller } = setup(async (term) => {
    calls.push(term);
    return [];
  });
  controller.input("ni");
  const firstId = [...scheduler.tasks.keys()][0];
  controller.input("nig");
  assert.equal(scheduler.tasks.has(firstId), false);
  assert.equal(scheduler.tasks.size, 1);
  const secondId = [...scheduler.tasks.keys()][0];
  scheduler.run(secondId);
  await flush();
  assert.deepEqual(calls, ["nig"]);
});

test("an answer to an older search is ignored", async () => {
  const first = deferred();
  const second = deferred();
  const pending = [first, second];
  const { scheduler, events, controller } = setup(() => pending.shift().promise);
  controller.input("night");
  const firstTimer = [...scheduler.tasks.keys()][0];
  scheduler.run(firstTimer);
  controller.input("night e");
  const secondTimer = [...scheduler.tasks.keys()][0];
  scheduler.run(secondTimer);

  first.resolve([{ name: "Old" }]);
  await flush();
  assert.deepEqual(events.results, []);
  second.resolve([{ name: "New" }]);
  await flush();
  assert.deepEqual(events.results, [{ results: [{ name: "New" }], term: "night e" }]);
});

test("clearing a short search cancels pending work and clears results", async () => {
  const pending = deferred();
  const { scheduler, events, controller } = setup(() => pending.promise);
  controller.input("night");
  const timerId = [...scheduler.tasks.keys()][0];
  scheduler.run(timerId);
  controller.input("n");
  assert.equal(events.cleared, 1);
  pending.resolve([{ name: "Old" }]);
  await flush();
  assert.deepEqual(events.results, []);
});

test("a search error is reported only when it is the latest", async () => {
  const first = deferred();
  const second = deferred();
  const pending = [first, second];
  const { scheduler, events, controller } = setup(() => pending.shift().promise);
  controller.input("night");
  scheduler.run([...scheduler.tasks.keys()][0]);
  controller.input("night e");
  scheduler.run([...scheduler.tasks.keys()][0]);
  first.reject(new Error("old"));
  await flush();
  assert.deepEqual(events.errors, []);
  second.reject(new Error("new"));
  await flush();
  assert.equal(events.errors.length, 1);
  assert.equal(events.errors[0].error.message, "new");
  assert.equal(events.errors[0].term, "night e");
});
