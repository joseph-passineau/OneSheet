import { element, jsonResponse } from "./setup_helpers.js";

export const MADE_UP_NUMBER = "482915";
export const SPACED_NUMBER = "482 915";
export const MADE_UP_KEY = "made-up-key";
const SECTION_NAMES = [
  "setup-pair",
  "setup-screen",
  "setup-key",
  "setup-language",
  "setup-rating",
  "setup-players",
  "now",
  "search",
  "settings",
  "settings-updates",
  "about",
  "pin",
];
const STEP_SECTIONS = [
  "setup-screen",
  "setup-key",
  "setup-language",
  "setup-rating",
  "setup-players",
];

function add(companion, className, tag = "div", text = "") {
  const node = element(className, tag, text);
  companion.append(node);
  return node;
}

function addSections(companion) {
  const sections = {};
  for (const name of SECTION_NAMES) {
    const section = element("", "section");
    section.dataset.screen = name;
    section.hidden = true;
    companion.append(section);
    sections[name] = section;
  }
  for (const name of STEP_SECTIONS) {
    sections[name].append(element("step setup-step", "p", ""));
  }
  return sections;
}

function addEverydayFields(companion) {
  const tabs = add(companion, "tabs", "nav");
  tabs.hidden = true;
  add(companion, "now-content", "div");
  add(companion, "now-error", "p").hidden = true;
  add(companion, "search", "input");
  add(companion, "search-results", "ul");
  add(companion, "no-results", "p").hidden = true;
  add(companion, "search-error", "p").hidden = true;
  return tabs;
}

function addPairFields(companion) {
  const input = add(companion, "pair-input", "input");
  const button = add(companion, "button button--primary pair-open", "button", "Start the setup");
  const error = add(companion, "error pair-error", "p");
  error.hidden = true;
  return { input, button, error };
}

function addPinFields(companion) {
  const input = add(companion, "pin-input", "input");
  const button = add(companion, "button button--primary pin-open", "button", "Open settings");
  const error = add(companion, "error pin-error", "p");
  error.hidden = true;
  return { input, button, error };
}

function addSetupFields(companion) {
  const rotations = ["none", "right", "left", "half"].map((value) => {
    const input = add(companion, "setup-rotation", "input");
    input.type = "radio";
    input.value = value;
    input.checked = value === "none";
    return input;
  });
  const screenNext = add(companion, "button setup-screen-next", "button", "The text is upright");
  const screenError = add(companion, "error setup-screen-error", "p");
  screenError.hidden = true;
  const keyInput = add(companion, "setup-key", "input");
  const keyButton = add(companion, "setup-key-next", "button", "Check the key and continue");
  const keyError = add(companion, "error setup-key-error", "p");
  keyError.hidden = true;
  add(companion, "setup-players", "div");
  add(companion, "setup-no-players", "p").hidden = true;
  add(companion, "setup-players-next", "button");
  add(companion, "error setup-players-error", "p").hidden = true;
  return { rotations, screenNext, screenError, keyInput, keyButton, keyError };
}

function makeFakeWindow(storage, timers) {
  const listeners = new Map();
  const window = {
    location: { hash: "", reload() {} },
    history: {
      replaceState(_state, _title, hash) {
        window.location.hash = hash;
      },
    },
    sessionStorage: storage,
    addEventListener(type, handler) {
      listeners.set(type, handler);
    },
    setTimeout(callback, delay) {
      const timer = { callback, delay, active: true };
      timers.push(timer);
      return timer;
    },
    clearTimeout(timer) {
      timer.active = false;
    },
  };
  return window;
}

function makeFakeDocument(companion) {
  return {
    querySelector: (selector) => (selector === ".companion" ? companion : null),
    createElement: (tag) => element("", tag),
    createTextNode: (text) => ({ textContent: text }),
    activeElement: null,
    addEventListener() {},
  };
}

export function buildCompanionDom(storage) {
  const companion = element("companion");
  const sections = addSections(companion);
  const tabs = addEverydayFields(companion);
  const pair = addPairFields(companion);
  const pin = addPinFields(companion);
  const setup = addSetupFields(companion);
  const timers = [];
  const window = makeFakeWindow(storage, timers);
  const document = makeFakeDocument(companion);
  class FakeEventSource {
    addEventListener() {}
    close() {}
  }
  return {
    companion,
    sections,
    tabs,
    pairInput: pair.input,
    pairButton: pair.button,
    pairError: pair.error,
    pinInput: pin.input,
    pinButton: pin.button,
    pinError: pin.error,
    ...setup,
    window,
    document,
    timers,
    FakeEventSource,
  };
}

function pairingRefusal() {
  return {
    ok: false,
    status: 401,
    json: async () => ({ detail: "Enter the PIN.", reason: "pairing" }),
  };
}

function pinRefusal() {
  return {
    ok: false,
    status: 401,
    json: async () => ({ detail: "Wrong number. Look at the display.", reason: "pin" }),
  };
}

function setupBody(state) {
  return {
    done: state.setupDone,
    has_key: false,
    key_from_environment: false,
    rotation: "none",
    language: "en-CA",
    rating_limit: "PG",
    players: null,
  };
}

function apiPairing(state, options) {
  const body = JSON.parse(options.body);
  state.pairingBodies.push(body);
  if (body.number.replace(/ /g, "") !== MADE_UP_NUMBER) {
    return {
      ok: false,
      status: 403,
      json: async () => ({ detail: "Wrong number. Look at the display." }),
    };
  }
  state.paired = true;
  return jsonResponse({});
}

function apiKey(state) {
  if (!state.keyRefused) return jsonResponse({});
  return pairingRefusal();
}

export function createApi() {
  const state = {
    paired: false,
    setupDone: false,
    keyRefused: false,
    failSetupOnce: false,
    pairingBodies: [],
    setupCalls: 0,
  };
  const routes = {
    "/api/setup": () => {
      state.setupCalls += 1;
      if (state.failSetupOnce) {
        state.failSetupOnce = false;
        throw new Error("made-up lost connection");
      }
      return state.paired ? jsonResponse(setupBody(state)) : pairingRefusal();
    },
    "/api/pairing/open": (options) => apiPairing(state, options),
    "/api/key": () => apiKey(state),
    "/api/settings": () => pinRefusal(),
    "/api/players": () => jsonResponse([]),
  };
  async function fetchMock(url, options = {}) {
    const route = routes[url];
    return route ? route(options) : jsonResponse({});
  }
  return { state, fetchMock };
}

export function activePoll(timers) {
  return timers.filter((timer) => timer.active && timer.delay === 3000).at(-1);
}
