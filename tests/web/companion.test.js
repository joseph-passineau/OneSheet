import assert from "node:assert/strict";
import { test } from "node:test";

class FakeElement {
  constructor(tag) {
    this.tagName = tag;
    this.className = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.href = "";
    this.scrollTop = 0;
    this.dataset = {};
    this.children = [];
    this.listeners = new Map();
  }

  append(...nodes) {
    this.children.push(...nodes);
  }

  replaceChildren(...nodes) {
    this.children = [...nodes];
  }

  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) ?? [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }

  fire(type) {
    for (const listener of this.listeners.get(type) ?? []) listener();
  }

  focus() {}

  querySelector() {
    return null;
  }
}

function setupDom() {
  const created = [];
  const sections = ["now", "search", "about"].map((name) => {
    const section = new FakeElement("section");
    section.dataset.screen = name;
    return section;
  });
  const fields = {
    ".now-content": new FakeElement("div"),
    ".now-error": new FakeElement("p"),
    ".search": new FakeElement("input"),
    ".search-results": new FakeElement("ul"),
    ".no-results": new FakeElement("p"),
    ".search-error": new FakeElement("p"),
  };
  fields[".no-results"].hidden = true;
  fields[".search-error"].hidden = true;
  const companion = new FakeElement("div");
  companion.querySelector = (selector) => fields[selector] ?? null;
  companion.querySelectorAll = (selector) => {
    if (selector === "[data-screen]") return sections;
    if (selector === "button.button, button.result") {
      return created.filter(
        (item) =>
          item.tagName === "button" &&
          (item.className.includes("button") || item.className.includes("result")),
      );
    }
    return [];
  };
  const document = {
    querySelector: (selector) => (selector === ".companion" ? companion : null),
    createElement: (tag) => {
      const element = new FakeElement(tag);
      created.push(element);
      return element;
    },
    createTextNode: (text) => ({ textContent: text }),
  };
  return { document, fields };
}

function setupWindow() {
  const window = {
    location: { hash: "" },
    history: { replaceState() {} },
    addEventListener() {},
    setTimeout(callback) {
      callback();
      return 1;
    },
    clearTimeout() {},
  };
  class FakeEventSource {
    addEventListener() {}
  }
  const fetch = async (url) => {
    if (String(url) === "/api/setup") {
      return { ok: true, json: async () => ({ done: true }) };
    }
    if (String(url).startsWith("/api/search")) {
      return {
        ok: true,
        json: async () => [
          {
            kind: "movie",
            tmdb_id: 11,
            name: "Night Express",
            meta: "Movie · 2019",
            poster_url: null,
          },
        ],
      };
    }
    return { ok: true, json: async () => ({}) };
  };
  return { window, FakeEventSource, fetch };
}

async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}

test("picking a search result empties the search screen for the next search", async () => {
  const { document, fields } = setupDom();
  const { window, FakeEventSource, fetch } = setupWindow();
  globalThis.document = document;
  globalThis.window = window;
  globalThis.EventSource = FakeEventSource;
  globalThis.fetch = fetch;
  await import("../../src/onesheet/web/static/companion.js");

  fields[".search"].value = "night";
  fields[".search"].fire("input");
  await flush();
  assert.equal(fields[".search-results"].children.length, 1);
  const row = fields[".search-results"].children[0];
  row.children[0].fire("click");
  await flush();
  assert.equal(window.location.hash, "#now");
  assert.equal(fields[".search"].value, "");
  assert.equal(fields[".search-results"].children.length, 0);
});
