/* Shared fake DOM and fetch helpers for the setup tests. */

import { createSetupController } from "../../src/onesheet/web/static/setup.js";

export class FakeNode {
  constructor(tag) {
    this.tagName = tag;
    this.className = "";
    this.textContent = "";
    this.hidden = false;
    this.disabled = false;
    this.value = "";
    this.checked = false;
    this.href = "";
    this.dataset = {};
    this.children = [];
    this.parent = null;
    this.listeners = new Map();
  }

  append(...nodes) {
    for (const node of nodes) {
      node.parent = this;
      this.children.push(node);
    }
  }

  replaceChildren(...nodes) {
    this.children = [];
    this.append(...nodes);
  }

  remove() {
    if (this.parent) this.parent.children = this.parent.children.filter((child) => child !== this);
  }

  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) ?? [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }

  fire(type, event = {}) {
    for (const listener of this.listeners.get(type) ?? []) listener(event);
  }

  matches(selector) {
    if (selector === "[data-screen]") return this.dataset.screen !== undefined;
    if (selector.startsWith('[data-screen="')) {
      return this.dataset.screen === selector.slice(14, -2);
    }
    if (selector.startsWith(".")) {
      return selector
        .slice(1)
        .split(".")
        .every((name) => this.className.split(" ").includes(name));
    }
    return false;
  }

  closest(selector) {
    let node = this;
    while (node) {
      if (node.matches(selector)) return node;
      node = node.parent;
    }
    return null;
  }

  querySelectorAll(selector) {
    const found = [];
    const visit = (node) => {
      for (const child of node.children) {
        if (child.matches(selector)) found.push(child);
        visit(child);
      }
    };
    visit(this);
    return found;
  }

  querySelector(selector) {
    return this.querySelectorAll(selector)[0] ?? null;
  }
}

export function element(className, tag = "div", text = "") {
  const node = new FakeNode(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function addSections(companion) {
  const steps = ["screen", "key", "language", "rating", "players"];
  for (const [index, step] of steps.entries()) {
    const section = element("");
    section.dataset.screen = `setup-${step}`;
    section.append(element("step setup-step", "p", `Step ${index + 1} of 5`));
    if (index > 0) {
      const back = element("button setup-back", "a", "Back");
      back.href = `#setup-${steps[index - 1]}`;
      section.append(back);
    }
    companion.append(section);
  }
}

function addChoices(companion, className, values, initial) {
  return values.map((value) => {
    const input = element(className, "input");
    input.value = value;
    input.checked = value === initial;
    companion.append(input);
    return input;
  });
}

function addControls(companion) {
  addSections(companion);
  addChoices(companion, "setup-rotation", ["none", "right", "left", "half"], "none");
  addChoices(companion, "setup-language", ["en-CA", "fr-CA"], "en-CA");
  addChoices(companion, "setup-rating", ["G", "PG", "PG-13", "R", "any"], "PG");
  const names = [
    ["setup-key", "input"],
    ["setup-key-next", "button"],
    ["error setup-key-error", "p"],
    ["setup-screen-next", "button"],
    ["error setup-screen-error", "p"],
    ["setup-language-next", "button"],
    ["error setup-language-error", "p"],
    ["setup-rating-next", "button"],
    ["error setup-rating-error", "p"],
    ["setup-players", "div"],
    ["setup-no-players", "p"],
    ["setup-players-next", "button"],
    ["error setup-players-error", "p"],
  ];
  for (const [className, tag] of names) companion.append(element(className, tag));
  companion.querySelector(".setup-key-next").textContent = "Check the key and continue";
  const empty = companion.querySelector(".setup-no-players");
  empty.textContent = "No player found yet. Turn on your TV or your Chromecast.";
  empty.hidden = true;
  for (const error of companion.querySelectorAll(".error")) error.hidden = true;
}

export function setupDom() {
  const companion = element("companion");
  const tabs = element("tabs", "nav");
  companion.append(tabs);
  addControls(companion);
  const find = (selector) => companion.querySelector(selector);
  return {
    companion,
    tabs,
    sections: Object.fromEntries(
      ["screen", "key", "language", "rating", "players"].map((step) => [
        step,
        find(`[data-screen="setup-${step}"]`),
      ]),
    ),
    rotation: companion.querySelectorAll(".setup-rotation"),
    language: companion.querySelectorAll(".setup-language"),
    rating: companion.querySelectorAll(".setup-rating"),
    keyInput: find(".setup-key"),
    keyButton: find(".setup-key-next"),
    keyError: find(".setup-key-error"),
    screenNext: find(".setup-screen-next"),
    screenError: find(".setup-screen-error"),
    languageNext: find(".setup-language-next"),
    languageError: find(".setup-language-error"),
    ratingNext: find(".setup-rating-next"),
    ratingError: find(".setup-rating-error"),
    playersList: find(".setup-players"),
    playersEmpty: find(".setup-no-players"),
    playersNext: find(".setup-players-next"),
    playersError: find(".setup-players-error"),
  };
}

export function fakeStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    values,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
}

export function jsonResponse(body, ok = true) {
  return { ok, json: async () => body };
}

export function setupData(overrides = {}) {
  return {
    done: false,
    has_key: false,
    key_from_environment: false,
    rotation: "none",
    language: "en-CA",
    rating_limit: "PG",
    players: null,
    ...overrides,
  };
}

export function makeController(dom, fetch, options = {}) {
  globalThis.document = { createElement: (tag) => new FakeNode(tag) };
  globalThis.fetch = fetch;
  const shown = [];
  const done = [];
  const timers = [];
  const controller = createSetupController({
    companion: dom.companion,
    onShowScreen: (screenId) => shown.push(screenId),
    onDone: () => done.push(true),
    schedule: (callback, delay) => {
      const timer = { callback, delay, active: true };
      timers.push(timer);
      return timer;
    },
    cancel: (timer) => {
      timer.active = false;
    },
    storage: options.storage ?? fakeStorage(),
  });
  return { controller, shown, done, timers };
}

export function choose(inputs, value) {
  for (const input of inputs) input.checked = input.value === value;
  const chosen = inputs.find((input) => input.value === value);
  chosen.fire("change");
  return chosen;
}

export async function flush() {
  await new Promise((resolve) => setImmediate(resolve));
  await new Promise((resolve) => setImmediate(resolve));
}
