import assert from "node:assert/strict";
import { test } from "node:test";

import { createChangeController } from "../../src/onesheet/web/static/settings.js";

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
}

test("a failed save goes back to the previous value and reports one sentence", async () => {
  const applied = [];
  const errors = [];
  const controller = createChangeController({
    initial: { rating_limit: "PG" },
    save: async () => {
      throw new Error("Could not save the setting. Try again.");
    },
    apply: (value) => applied.push(value.rating_limit),
    onError: (error) => errors.push(error.message),
  });

  await controller.change({ rating_limit: "R" });

  assert.deepEqual(applied, ["R", "PG"]);
  assert.deepEqual(errors, ["Could not save the setting. Try again."]);
  assert.equal(controller.values.rating_limit, "PG");
});

test("two quick changes send one save at a time and keep the latest", async () => {
  const pending = [deferred(), deferred()];
  const calls = [];
  const applied = [];
  const errors = [];
  const controller = createChangeController({
    initial: { rating_limit: "PG" },
    save: (value) => {
      calls.push(value.rating_limit);
      return pending[calls.length - 1].promise;
    },
    apply: (value) => applied.push(value.rating_limit),
    onError: (error) => errors.push(error.message),
  });

  const first = controller.change({ rating_limit: "R" });
  const second = controller.change({ rating_limit: "G" });
  assert.deepEqual(calls, ["R"]);
  assert.deepEqual(applied, ["R", "G"]);

  pending[0].resolve({});
  await flush();
  assert.deepEqual(calls, ["R", "G"]);
  pending[1].resolve({});
  await Promise.all([first, second]);

  assert.deepEqual(applied, ["R", "G"]);
  assert.deepEqual(errors, []);
  assert.equal(controller.values.rating_limit, "G");
});

test("two failed saves go back to the last saved value", async () => {
  const pending = [deferred(), deferred()];
  const calls = [];
  const applied = [];
  const errors = [];
  const controller = createChangeController({
    initial: { rating_limit: "PG" },
    save: (value) => {
      calls.push(value.rating_limit);
      return pending[calls.length - 1].promise;
    },
    apply: (value) => applied.push(value.rating_limit),
    onError: (error) => errors.push(error.message),
  });

  const first = controller.change({ rating_limit: "R" });
  const second = controller.change({ rating_limit: "G" });
  pending[0].reject(new Error("The first change failed."));
  await flush();
  assert.deepEqual(calls, ["R", "G"]);
  pending[1].reject(new Error("The second change failed."));
  await Promise.all([first, second]);

  assert.deepEqual(applied, ["R", "G", "PG"]);
  assert.deepEqual(errors, ["The second change failed."]);
  assert.equal(controller.values.rating_limit, "PG");
});

test("a failed latest change after an earlier one rolls back to the previous value", async () => {
  const pending = [deferred(), deferred()];
  const applied = [];
  const errors = [];
  const controller = createChangeController({
    initial: { rating_limit: "PG" },
    save: () => pending[applied.length - 1].promise,
    apply: (value) => applied.push(value.rating_limit),
    onError: (error) => errors.push(error.message),
  });

  const first = controller.change({ rating_limit: "R" });
  const second = controller.change({ rating_limit: "G" });
  pending[0].resolve({});
  await flush();
  pending[1].reject(new Error("The second change failed."));
  await Promise.all([first, second]);

  assert.deepEqual(applied, ["R", "G", "R"]);
  assert.deepEqual(errors, ["The second change failed."]);
  assert.equal(controller.values.rating_limit, "R");
});
