import assert from "node:assert/strict";
import { test } from "node:test";

import {
  allowsPosterFailureNotice,
  createPosterLoader,
  createPosterState,
  decidePoster,
  posterFailureState,
  qrCodeUrl,
  shouldPlayPowerOn,
} from "../../src/onesheet/web/static/display_logic.js";

function view(overrides = {}) {
  return {
    marquee: "Now playing",
    poster: { url: "https://images.test/original/a.svg", title: "The Last Lighthouse" },
    facts: [["Time left", "47 min"]],
    progress: 64,
    ...overrides,
  };
}

function fakeImages() {
  const images = [];
  return {
    images,
    createImage() {
      const image = { src: "", onload: null, onerror: null };
      images.push(image);
      return image;
    },
  };
}

test("power-on plays for the first view and when the title or marquee changes", () => {
  assert.equal(shouldPlayPowerOn(null, view()), true);
  assert.equal(
    shouldPlayPowerOn(view(), view({ poster: { title: "Night Express", url: "x" } })),
    true,
  );
  assert.equal(shouldPlayPowerOn(view(), view({ marquee: "Intermission" })), true);
});

test("power-on does not play when only a time or poster address changes", () => {
  const changed = view({
    poster: { url: "https://images.test/original/b.svg", title: "The Last Lighthouse" },
    facts: [["Time left", "46 min"]],
    progress: 65,
  });
  assert.equal(shouldPlayPowerOn(view(), changed), false);
});

test("power-on does not play when the question appears or disappears under the same poster", () => {
  const idle = {
    state: "idle",
    marquee: "Previously shown",
    poster: { url: "https://images.test/original/a.svg", title: "The Last Lighthouse" },
    facts: [["Last played", "October 12"]],
    progress: null,
    ask: null,
  };
  const asked = {
    ...idle,
    ask: { question: "What are you watching?", detail: "Netflix is playing." },
  };
  assert.equal(shouldPlayPowerOn(idle, asked), false);
  assert.equal(shouldPlayPowerOn(asked, idle), false);
});

test("power-on plays between idle posters when the title or marquee changes", () => {
  const first = {
    state: "idle",
    marquee: "Previously shown",
    poster: { url: "https://images.test/original/a.svg", title: "The Last Lighthouse" },
  };
  const otherTitle = {
    ...first,
    poster: { url: "https://images.test/original/b.svg", title: "Paper Foxes" },
  };
  const otherKind = { ...first, marquee: "Coming soon" };
  assert.equal(shouldPlayPowerOn(first, otherTitle), true);
  assert.equal(shouldPlayPowerOn(first, otherKind), true);
  assert.equal(shouldPlayPowerOn(first, { ...first, state: "dark" }), false);
});

test("the poster failure notice is only for a playing title", () => {
  assert.equal(allowsPosterFailureNotice({ state: "now-playing" }), true);
  assert.equal(allowsPosterFailureNotice({ state: "intermission" }), true);
  assert.equal(allowsPosterFailureNotice({ state: "idle" }), false);
  assert.equal(allowsPosterFailureNotice({ state: "notice" }), false);
  assert.equal(allowsPosterFailureNotice({ state: "dark" }), false);
});

test("a failed poster keeps the previous poster address and retries later", () => {
  const a = { url: "https://images.test/original/a.svg", title: "A" };
  const b = { url: "https://images.test/original/b.svg", title: "B" };
  const shown = { ...createPosterState(), shownUrl: a.url, pendingUrl: b.url };
  const failed = posterFailureState(shown, b, 1000);
  assert.equal(failed.shownUrl, a.url);
  assert.equal(failed.pendingUrl, null);
  assert.equal(failed.failedUrl, b.url);
  assert.equal(failed.failedAt, 1000);
  assert.equal(decidePoster(failed, b, 1050).action, "failure");
  assert.equal(decidePoster(failed, b, 61000).action, "load");
});

test("the QR image address changes whenever the companion address changes", () => {
  const first = qrCodeUrl("192.0.2.10:8080");
  const second = qrCodeUrl("192.0.2.20:8080");
  assert.equal(first, "/code.svg?address=192.0.2.10%3A8080");
  assert.equal(second, "/code.svg?address=192.0.2.20%3A8080");
  assert.notEqual(first, second);
  assert.equal(qrCodeUrl(null), "/code.svg");
});

test("a poster is only replaced after it has completely loaded", () => {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  const loaded = [];
  loader.load(view().poster, {
    onLoaded: (image) => loaded.push(image),
    onFailed: () => assert.fail("should not fail"),
  });
  assert.equal(fakes.images.length, 1);
  assert.equal(fakes.images[0].src, "https://images.test/original/a.svg");
  assert.deepEqual(loaded, []);
  fakes.images[0].onload();
  assert.deepEqual(loaded, [fakes.images[0]]);
});

test("only the latest poster counts while an older one is still loading", () => {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  const loadedTitles = [];
  const first = { url: "https://images.test/original/a.svg", title: "First" };
  const second = { url: "https://images.test/original/b.svg", title: "Second" };
  loader.load(first, {
    onLoaded: () => loadedTitles.push("first"),
    onFailed: () => assert.fail("stale failure must be ignored"),
  });
  loader.load(second, {
    onLoaded: () => loadedTitles.push("second"),
    onFailed: () => assert.fail("should not fail"),
  });
  assert.equal(fakes.images[0].src, first.url);
  assert.equal(fakes.images[1].src, second.url);
  fakes.images[0].onload();
  assert.deepEqual(loadedTitles, []);
  fakes.images[0].onerror();
  assert.deepEqual(loadedTitles, []);
  fakes.images[1].onload();
  assert.deepEqual(loadedTitles, ["second"]);
});

test("poster decisions keep, wait, load, fail and cancel an old pending load", () => {
  const a = { url: "https://images.test/original/a.svg", title: "A" };
  const b = { url: "https://images.test/original/b.svg", title: "B" };
  const initial = createPosterState();
  const loadA = decidePoster(initial, a);
  assert.equal(loadA.action, "load");
  assert.equal(loadA.state.pendingUrl, a.url);

  const shownA = { ...loadA.state, shownUrl: a.url, pendingUrl: null };
  const waitA = decidePoster(shownA, a);
  assert.equal(waitA.action, "keep");

  const loadB = decidePoster(shownA, b);
  assert.equal(loadB.action, "load");
  assert.equal(loadB.state.pendingUrl, b.url);
  assert.equal(decidePoster(loadB.state, b).action, "wait");

  const backToA = decidePoster(loadB.state, a);
  assert.equal(backToA.action, "keep");
  assert.equal(backToA.state.shownUrl, a.url);
  assert.equal(backToA.state.pendingUrl, null);

  const failedB = { ...loadB.state, shownUrl: null, pendingUrl: null, failedUrl: b.url };
  assert.equal(decidePoster(failedB, b).action, "failure");
});

test("a failed poster is tried again after sixty seconds while still wanted", () => {
  const b = { url: "https://images.test/original/b.svg", title: "B" };
  const failed = {
    shownUrl: null,
    pendingUrl: null,
    failedUrl: b.url,
    failedAt: 1000,
  };
  assert.equal(decidePoster(failed, b, 1000 + 59999).action, "failure");
  const retry = decidePoster(failed, b, 1000 + 60000);
  assert.equal(retry.action, "load");
  assert.equal(retry.state.pendingUrl, b.url);
  assert.equal(retry.state.failedUrl, null);
  assert.equal(retry.state.failedAt, null);
});

test("a poster that cannot load reports failure and stale failures are ignored", () => {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  const failures = [];
  loader.load(
    { url: "https://images.test/original/a.svg", title: "First" },
    {
      onLoaded: () => assert.fail("should not load"),
      onFailed: () => failures.push("first"),
    },
  );
  loader.load(
    { url: "https://images.test/original/b.svg", title: "Second" },
    {
      onLoaded: () => assert.fail("should not load"),
      onFailed: () => failures.push("second"),
    },
  );
  fakes.images[0].onerror();
  fakes.images[1].onerror();
  assert.deepEqual(failures, ["second"]);
});

test("invalidating cancels a poster that is still loading", () => {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  loader.load(view().poster, {
    onLoaded: () => assert.fail("cancelled load must be ignored"),
    onFailed: () => assert.fail("cancelled load must be ignored"),
  });
  loader.invalidate();
  fakes.images[0].onload();
  fakes.images[0].onerror();
});
