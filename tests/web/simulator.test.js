import assert from "node:assert/strict";
import { test } from "node:test";

import { element, flush } from "./setup_helpers.js";

function simulatorDom() {
  const status = element("status", "p");
  const film = element("", "button", "Film from the start");
  film.dataset.scenario = "film-from-start";
  const lost = element("", "button", "Network lost");
  lost.dataset.network = "false";
  const back = element("", "button", "Network back");
  back.dataset.network = "true";
  return { status, film, lost, back };
}

function installSimulator({ status, film, lost, back }, calls) {
  globalThis.document = {
    querySelector: (selector) => (selector === ".status" ? status : null),
    querySelectorAll: (selector) => {
      if (selector === "[data-scenario]") return [film];
      if (selector === "[data-network]") return [lost, back];
      return [];
    },
  };
  globalThis.fetch = async (url, options = {}) => {
    calls.push({ url, method: options.method, body: JSON.parse(options.body) });
    return { ok: true };
  };
}

test("scenario and network buttons send their requests and update the status", async () => {
  const calls = [];
  const dom = simulatorDom();
  installSimulator(dom, calls);
  await import("../../src/onesheet/simulator/static/simulator.js");

  dom.film.fire("click");
  await flush();
  assert.deepEqual(calls[0], {
    url: "/simulator/start",
    method: "POST",
    body: { scenario: "film-from-start" },
  });
  assert.equal(dom.status.textContent, "Playing: Film from the start");
  assert.equal(dom.film.disabled, false);

  dom.lost.fire("click");
  await flush();
  assert.deepEqual(calls[1], {
    url: "/simulator/network",
    method: "POST",
    body: { online: false },
  });
  assert.equal(dom.status.textContent, "Network lost");

  dom.back.fire("click");
  await flush();
  assert.deepEqual(calls[2], {
    url: "/simulator/network",
    method: "POST",
    body: { online: true },
  });
  assert.equal(dom.status.textContent, "Network back");
});
