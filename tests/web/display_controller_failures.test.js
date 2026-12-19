import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createDisplayController,
  createPosterLoader,
} from "../../src/onesheet/web/static/display_logic.js";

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

function view(overrides = {}) {
  return {
    state: "now-playing",
    marquee: "Now playing",
    poster: { id: "movie:10", url: "/posters/a.jpg", title: "Film A" },
    facts: [],
    progress: 50,
    message: null,
    notice: null,
    ask: null,
    shift: true,
    dimmed: false,
    ...overrides,
  };
}

function setup() {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  const applied = [];
  const failed = [];
  const controller = createDisplayController({
    loader,
    schedule: () => 1,
    cancel: () => {},
    onApply: (next, options) => applied.push({ view: next, ...options }),
    onFade: () => {},
    onFailure: (next) => failed.push(next),
  });
  return { fakes, controller, applied, failed };
}

test("a failed idle poster after a film shows a notice instead of keeping the film", () => {
  const { fakes, controller, applied, failed } = setup();
  const film = view();
  controller.accept(film);
  fakes.images[0].onload();

  const idle = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { id: "movie:20", url: "/posters/idle.jpg", title: "Paper Foxes" },
    facts: [["Last played", "October 12"]],
  });
  controller.accept(idle);
  fakes.images[1].onerror();
  assert.deepEqual(failed, [idle]);
  assert.equal(applied.length, 1);
});

test("a failed idle poster after an unknown title shows a notice", () => {
  const { fakes, controller, failed } = setup();
  const unknown = view({
    state: "notice",
    marquee: "Now playing",
    poster: null,
    notice: { heading: "What are you watching?", lines: ["Netflix is playing"], show_code: true },
  });
  controller.accept(unknown);
  const idle = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { id: "movie:20", url: "/posters/idle.jpg", title: "Paper Foxes" },
  });
  controller.accept(idle);
  fakes.images[0].onerror();
  assert.deepEqual(failed, [idle]);
});

test("a failed next poster of the same title is tried again later", () => {
  const fakes = fakeImages();
  const loader = createPosterLoader(fakes.createImage);
  const timers = [];
  const faded = [];
  const controller = createDisplayController({
    loader,
    schedule: (callback, delay) => {
      timers.push({ callback, delay });
      return timers.length;
    },
    cancel: () => {},
    onApply: () => {},
    onFade: (next) => faded.push(next),
    onFailure: () => assert.fail("same-title failure must not show a notice"),
  });
  const first = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { id: "movie:20", url: "/posters/idle1.jpg", title: "Paper Foxes" },
  });
  controller.accept(first);
  fakes.images[0].onload();
  const second = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { id: "movie:20", url: "/posters/idle2.jpg", title: "Paper Foxes" },
  });
  controller.accept(second);
  fakes.images[1].onerror();
  assert.deepEqual(faded, []);
  const retry = timers.find((timer) => timer.delay === 60000);
  assert.ok(retry);
  retry.callback();
  assert.equal(fakes.images.length, 3);
  assert.equal(fakes.images[2].src, "/posters/idle2.jpg");
  fakes.images[2].onload();
  assert.deepEqual(faded, [second]);
});

test("a failed idle poster after another idle poster keeps the previous screen", () => {
  const { fakes, controller, applied, failed } = setup();
  const first = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { id: "movie:20", url: "/posters/idle1.jpg", title: "Paper Foxes" },
  });
  controller.accept(first);
  fakes.images[0].onload();
  const second = view({
    state: "idle",
    marquee: "Coming soon",
    poster: { id: "movie:21", url: "/posters/idle2.jpg", title: "Night Express" },
  });
  controller.accept(second);
  fakes.images[1].onerror();
  assert.deepEqual(failed, []);
  assert.equal(applied.length, 1);
  assert.equal(applied[0].view, first);
});
