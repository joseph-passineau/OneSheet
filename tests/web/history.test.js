import assert from "node:assert/strict";
import { test } from "node:test";

import { createHistoryController } from "../../src/onesheet/web/static/history.js";

const LIGHTHOUSE = { kind: "movie", tmdb_id: 10, name: "The Last Lighthouse" };
const SHOW = { kind: "tv", tmdb_id: 20, name: "Hollow Orbit" };

test("removing one title can be undone", async () => {
  const removed = [];
  const restored = [];
  const changes = [];
  const errors = [];
  const controller = createHistoryController({
    load: async () => [LIGHTHOUSE, SHOW],
    remove: async (line) => {
      removed.push(line);
    },
    restore: async (line) => {
      restored.push(line);
    },
    clear: async () => {},
    onChange: (state) => {
      changes.push({
        lines: state.lines.map((line) => line.tmdb_id),
        undo: state.undo === null ? null : state.undo.line.tmdb_id,
      });
    },
    onError: (error) => errors.push(error.message),
  });

  await controller.loadHistory();
  assert.equal(await controller.removeLine(LIGHTHOUSE), true);
  assert.deepEqual(removed, [LIGHTHOUSE]);
  assert.deepEqual(changes.at(-1), { lines: [20], undo: 10 });
  assert.equal(await controller.undoRemoval(), true);
  assert.deepEqual(restored, [LIGHTHOUSE]);
  assert.deepEqual(changes.at(-1), { lines: [10, 20], undo: null });
  assert.deepEqual(errors, []);
});

test("a restore that can no longer be undone shows the answer and clears undo", async () => {
  const changes = [];
  const errors = [];
  const controller = createHistoryController({
    load: async () => [LIGHTHOUSE],
    remove: async () => {},
    restore: async () => {
      throw new Error("This can no longer be undone.");
    },
    clear: async () => {},
    onChange: (state) => changes.push(state.undo),
    onError: (error) => errors.push(error.message),
  });

  await controller.loadHistory();
  await controller.removeLine(LIGHTHOUSE);
  assert.equal(await controller.undoRemoval(), false);
  assert.deepEqual(errors, ["This can no longer be undone."]);
  assert.equal(changes.at(-1), null);
});

test("clearing removes every title and undo", async () => {
  let cleared = 0;
  const changes = [];
  const controller = createHistoryController({
    load: async () => [LIGHTHOUSE, SHOW],
    remove: async () => {},
    restore: async () => {},
    clear: async () => {
      cleared += 1;
    },
    onChange: (state) => changes.push(state),
    onError: () => assert.fail("should not fail"),
  });

  await controller.loadHistory();
  await controller.removeLine(LIGHTHOUSE);
  assert.equal(await controller.clearHistory(), true);
  assert.equal(cleared, 1);
  assert.deepEqual(changes.at(-1), { lines: [], undo: null });
});
