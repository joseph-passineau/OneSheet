import assert from "node:assert/strict";
import { test } from "node:test";

import {
  CLOSED,
  openContentStream,
  RECONNECT_DELAY_MS,
} from "../../src/onesheet/web/static/connection.js";

class FakeSource {
  constructor() {
    this.listeners = new Map();
    this.closed = false;
    this.readyState = 1;
    this.onerror = null;
  }

  addEventListener(name, listener) {
    this.listeners.set(name, listener);
  }

  emit(name, data) {
    const listener = this.listeners.get(name);
    listener({ data: JSON.stringify(data) });
  }

  close() {
    this.closed = true;
  }
}

function setup() {
  const sources = [];
  const scheduled = [];
  const views = [];
  const stop = openContentStream({
    createSource() {
      const source = new FakeSource();
      sources.push(source);
      return source;
    },
    onView: (view) => views.push(view),
    schedule: (callback, delay) => scheduled.push({ callback, delay }),
  });
  return { sources, scheduled, views, stop };
}

test("a content event is passed as a parsed view", () => {
  const { sources, views, stop } = setup();
  assert.equal(sources.length, 1);
  sources[0].emit("content", { marquee: "Now playing" });
  assert.deepEqual(views, [{ marquee: "Now playing" }]);
  stop();
  assert.equal(sources[0].closed, true);
});

test("a network problem reconnects by itself and keeps the last picture", () => {
  const { sources, scheduled, views, stop } = setup();
  sources[0].emit("content", { marquee: "Now playing" });
  sources[0].readyState = 0;
  sources[0].onerror();
  assert.deepEqual(views, [{ marquee: "Now playing" }]);
  assert.deepEqual(scheduled, []);
  stop();
});

test("a closed EventSource is replaced five seconds later", () => {
  const { sources, scheduled, views, stop } = setup();
  sources[0].readyState = CLOSED;
  sources[0].onerror();
  sources[0].onerror();
  assert.equal(sources[0].closed, true);
  assert.equal(scheduled.length, 1);
  assert.equal(scheduled[0].delay, RECONNECT_DELAY_MS);
  scheduled[0].callback();
  assert.equal(sources.length, 2);
  sources[0].emit("content", { marquee: "stale" });
  sources[1].emit("content", { marquee: "fresh" });
  assert.deepEqual(views, [{ marquee: "fresh" }]);
  stop();
  assert.equal(sources[1].closed, true);
});

test("stopping prevents a scheduled reconnect", () => {
  const { sources, scheduled, views, stop } = setup();
  sources[0].readyState = CLOSED;
  sources[0].onerror();
  stop();
  scheduled[0].callback();
  assert.equal(sources.length, 1);
  assert.deepEqual(views, []);
});
