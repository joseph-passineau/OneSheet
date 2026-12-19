import assert from "node:assert/strict";
import { test } from "node:test";

import { createNowScreen } from "../../src/onesheet/web/static/now.js";

class FakeElement {
  constructor(tag) {
    this.tagName = tag;
    this.className = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.children = [];
    this.listeners = [];
  }

  append(...nodes) {
    this.children.push(...nodes);
  }

  replaceChildren(...nodes) {
    this.children = [...nodes];
  }

  addEventListener(type, listener) {
    if (type === "click") this.listeners.push(listener);
  }

  fireClick() {
    for (const listener of this.listeners) listener();
  }
}

function flush() {
  return new Promise((resolve) => setImmediate(resolve));
}

function setup() {
  const created = [];
  globalThis.document = {
    createElement(tag) {
      const element = new FakeElement(tag);
      created.push(element);
      return element;
    },
  };
  const companion = { querySelectorAll: () => [] };
  const context = {
    companion,
    nowContent: new FakeElement("div"),
    nowError: new FakeElement("p"),
    isBusy: () => false,
    setBusy: () => {},
    optionItem: () => null,
  };
  return { context, created, screen: createNowScreen(context) };
}

function darkView(canLightUp) {
  return {
    kind: "nothing",
    title: null,
    meta: null,
    poster_url: null,
    heading: null,
    lines: ["Nothing is playing", "The screen is dark until 7 AM."],
    suggestions: [],
    hint: null,
    can_light_up: canLightUp,
  };
}

test("a dark screen offers light up for thirty minutes and posts light-up", async () => {
  const { context, screen } = setup();
  const fetched = [];
  globalThis.fetch = async (url, options) => {
    fetched.push({ url, options });
    return { ok: true, json: async () => ({}) };
  };
  screen.renderNow(darkView(true));
  const button = context.nowContent.children.find(
    (child) => child.textContent === "Light up for 30 minutes",
  );
  assert.ok(button);
  assert.match(button.className, /button--primary/);

  button.fireClick();
  await flush();
  assert.equal(fetched.length, 1);
  assert.equal(fetched[0].url, "/api/light-up");
  assert.equal(fetched[0].options.method, "POST");
});

test("a dark screen with no kind chosen does not offer light up", () => {
  const { context, screen } = setup();
  screen.renderNow(darkView(false));
  const labels = context.nowContent.children.map((child) => child.textContent);
  assert.ok(!labels.includes("Light up for 30 minutes"));
  assert.ok(labels.includes("Pick a title"));
});
