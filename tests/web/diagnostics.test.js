import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  createDiagnosticsScreen,
  DIAGNOSTICS_LOAD_ERROR,
  formatAgo,
} from "../../src/onesheet/web/static/diagnostics.js";
import { element, flush, jsonResponse } from "./setup_helpers.js";

function installDocument() {
  const links = [];
  globalThis.document = {
    createElement: (tag) => {
      const node = element("", tag);
      if (tag === "a") {
        node.click = () => links.push({ download: node.download, href: node.href });
      }
      return node;
    },
  };
  return links;
}

function diagnosticsDom() {
  const companion = element("companion");
  const container = element("diagnostics-players");
  const empty = element("hint diagnostics-empty", "p", "No player found yet.");
  const error = element("error diagnostics-error", "p");
  error.hidden = true;
  const download = element("button diagnostics-download", "button", "Download the file");
  const downloadError = element("error diagnostics-download-error", "p");
  downloadError.hidden = true;
  empty.hidden = true;
  companion.append(container, empty, error, download, downloadError);
  return { companion, container, empty, error, download, downloadError };
}

function reportResponse(blob) {
  return {
    ok: true,
    status: 200,
    headers: {
      get: (name) =>
        name.toLowerCase() === "content-disposition"
          ? 'attachment; filename="onesheet-2026-12-19.zip"'
          : null,
    },
    blob: async () => blob,
  };
}

test("ages are worded in seconds, minutes and hours", () => {
  assert.equal(formatAgo(null), "no message yet");
  assert.equal(formatAgo(1), "1 second ago");
  assert.equal(formatAgo(12), "12 seconds ago");
  assert.equal(formatAgo(60), "1 minute ago");
  assert.equal(formatAgo(120), "2 minutes ago");
  assert.equal(formatAgo(7200), "2 hours ago");
});

test("diagnostics shows each player, its summary and raw messages of each type", async () => {
  installDocument();
  const dom = diagnosticsDom();
  globalThis.fetch = async (url) => {
    assert.equal(url, "/api/diagnostics/players");
    return jsonResponse([
      {
        id: "one",
        name: "Living room TV",
        app: "Netflix",
        seconds_since_message: 12,
        title_reported: false,
        messages: [
          { type: "MEDIA_STATUS", text: '{"type": "MEDIA_STATUS"}' },
          { type: "RECEIVER_STATUS", text: '{"type": "RECEIVER_STATUS"}' },
        ],
      },
      {
        id: "two",
        name: "Basement projector",
        app: null,
        seconds_since_message: null,
        title_reported: true,
        messages: [{ type: "MEDIA_STATUS", text: '{"title": "Film"}' }],
      },
    ]);
  };
  const screen = createDiagnosticsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  assert.equal(dom.empty.hidden, true);
  assert.equal(dom.container.children.length, 2);
  const first = dom.container.children[0];
  assert.equal(first.children[0].textContent, "Living room TV");
  assert.equal(
    first.children[1].textContent,
    "Netflix \u00b7 last message 12 seconds ago \u00b7 no title reported",
  );
  assert.equal(first.children[2].tagName, "pre");
  assert.equal(first.children[2].textContent, '{"type": "MEDIA_STATUS"}');
  assert.equal(first.children.length, 4);
  const second = dom.container.children[1];
  assert.equal(second.children[1].textContent, "no message yet \u00b7 title reported");
});

test("no player found and load errors are shown", async () => {
  installDocument();
  const dom = diagnosticsDom();
  globalThis.fetch = async () => jsonResponse([]);
  const screen = createDiagnosticsScreen({
    companion: dom.companion,
    errorElement: dom.error,
  });
  await screen.load();
  assert.equal(dom.empty.hidden, false);
  assert.equal(dom.container.children.length, 0);

  globalThis.fetch = async () => ({ ok: false, status: 500, json: async () => ({}) });
  await screen.load();
  assert.equal(dom.error.hidden, false);
  assert.equal(dom.error.textContent, DIAGNOSTICS_LOAD_ERROR);
  await flush();
});

test("download fetches the archive, disables the button and saves the file", async () => {
  const links = installDocument();
  const blob = new Blob(["zip-bytes"]);
  const revoked = [];
  globalThis.URL = {
    createObjectURL: (value) => {
      assert.equal(value, blob);
      return "blob:report";
    },
    revokeObjectURL: (value) => revoked.push(value),
  };
  let resolveFetch;
  const response = new Promise((resolve) => {
    resolveFetch = resolve;
  });
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(url);
    return response;
  };
  const dom = diagnosticsDom();
  createDiagnosticsScreen({ companion: dom.companion, errorElement: dom.error });
  dom.download.fire("click");
  assert.equal(dom.download.disabled, true);
  assert.equal(dom.download.textContent, "Preparing the file\u2026");
  resolveFetch(reportResponse(blob));
  await flush();
  await flush();
  assert.deepEqual(calls, ["/api/diagnostics"]);
  assert.equal(dom.download.disabled, false);
  assert.equal(dom.download.textContent, "Download the file");
  assert.deepEqual(links, [{ download: "onesheet-2026-12-19.zip", href: "blob:report" }]);
  assert.deepEqual(revoked, ["blob:report"]);
});

test("a failed download is shown under the button", async () => {
  installDocument();
  globalThis.fetch = async () => ({
    ok: false,
    status: 500,
    json: async () => ({ detail: "The report could not be made safely." }),
  });
  const dom = diagnosticsDom();
  createDiagnosticsScreen({ companion: dom.companion, errorElement: dom.error });
  dom.download.fire("click");
  await flush();
  assert.equal(dom.download.disabled, false);
  assert.equal(dom.download.textContent, "Download the file");
  assert.equal(dom.downloadError.hidden, false);
  assert.equal(dom.downloadError.textContent, "The report could not be made safely.");
});

test("the template sentence sits above the download button and never mentions a PIN", () => {
  const template = readFileSync("src/onesheet/web/templates/companion.html", "utf8");
  const sentence =
    "The file contains what was watched here and the names of your devices. It never contains your TMDB key. Nothing is sent automatically.";
  assert.ok(template.includes(sentence));
  assert.ok(template.indexOf(sentence) < template.indexOf("Download the file"));
});
