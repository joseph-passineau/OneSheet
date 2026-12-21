import assert from "node:assert/strict";
import { test } from "node:test";

import { createNoticeLine } from "../../src/onesheet/web/static/display_notice.js";
import { element } from "./setup_helpers.js";

test("a notice line draws its code in its own strong element", () => {
  globalThis.document = { createElement: (tag) => element("", tag) };
  const line = createNoticeLine({
    text: "Then type this number on your phone:",
    address: null,
    code: "482 915",
  });
  assert.equal(line.tagName, "p");
  assert.equal(line.textContent, "Then type this number on your phone:");
  assert.equal(line.children.length, 1);
  assert.equal(line.children[0].tagName, "strong");
  assert.equal(line.children[0].className, "notice__code");
  assert.equal(line.children[0].textContent, "482 915");
});

test("a notice line can carry an address without a code", () => {
  globalThis.document = { createElement: (tag) => element("", tag) };
  const line = createNoticeLine({
    text: "Use a phone on the same Wi-Fi network, or open",
    address: "192.0.2.10:8080",
    code: null,
  });
  assert.equal(line.children.length, 1);
  assert.equal(line.children[0].textContent, "192.0.2.10:8080");
  assert.equal(line.children[0].className, "");
});
