import assert from "node:assert/strict";
import { test } from "node:test";

import {
  createDisplayController,
  createPosterLoader,
  displayFlags,
  POSTER_FADE_MS,
  POSTER_LOAD_TIMEOUT_MS,
  shouldPlayPowerOn,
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

function fakeTimers() {
  let nextId = 1;
  const timers = [];
  return {
    timers,
    schedule(callback, delay) {
      const timer = { id: nextId, callback, delay, active: true };
      nextId += 1;
      timers.push(timer);
      return timer.id;
    },
    cancel(id) {
      const timer = timers.find((item) => item.id === id);
      if (timer) timer.active = false;
    },
    fire(delay) {
      const timer = timers.find((item) => item.active && item.delay === delay);
      assert.ok(timer, `no active timer of ${delay} ms`);
      timer.active = false;
      timer.callback();
      return timer;
    },
  };
}

function view(overrides = {}) {
  return {
    state: "now-playing",
    marquee: "Now playing",
    poster: { url: "/posters/a.jpg", title: "Film A" },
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
  const timers = fakeTimers();
  const applied = [];
  const faded = [];
  const failed = [];
  const controller = createDisplayController({
    loader,
    schedule: (callback, delay) => timers.schedule(callback, delay),
    cancel: (id) => timers.cancel(id),
    onApply: (next, options) => applied.push({ view: next, ...options }),
    onFade: (next) => faded.push(next),
    onFailure: (next) => failed.push(next),
  });
  return { fakes, timers, controller, applied, faded, failed };
}

test("shift and dimming flags and visual durations match the page rules", () => {
  assert.deepEqual(displayFlags(view({ shift: true, dimmed: false })), {
    dimmed: false,
    shift: true,
  });
  assert.deepEqual(displayFlags(view({ shift: false, dimmed: true })), {
    dimmed: true,
    shift: false,
  });
  assert.deepEqual(displayFlags(view({ shift: undefined, dimmed: undefined })), {
    dimmed: false,
    shift: true,
  });
  assert.equal(POSTER_FADE_MS, 3000);
  assert.equal(POSTER_LOAD_TIMEOUT_MS, 10000);
});

test("another title applies marquee, poster and footer together after loading", () => {
  const { fakes, controller, applied } = setup();
  const first = view();
  controller.accept(first);
  assert.equal(applied.length, 0);
  assert.equal(fakes.images.length, 1);
  fakes.images[0].onload();
  assert.equal(applied.length, 1);
  assert.equal(applied[0].view, first);
  assert.equal(applied[0].keepPoster, false);

  const second = view({
    poster: { url: "/posters/b.jpg", title: "Film B" },
    facts: [["Ends at", "9 PM"]],
  });
  controller.accept(second);
  assert.equal(applied.length, 1);
  assert.equal(fakes.images.length, 2);
  fakes.images[1].onload();
  assert.equal(applied.length, 2);
  assert.equal(applied[1].view, second);
  assert.equal(applied[1].keepPoster, false);
});

test("a same-title other poster fades and a failed one leaves the current poster", () => {
  const { fakes, controller, applied, faded, failed } = setup();
  const first = view({
    poster: { id: "movie:10", url: "/posters/a.jpg", title: "Film A" },
  });
  controller.accept(first);
  fakes.images[0].onload();

  const second = view({
    poster: { id: "movie:10", url: "/posters/a2.jpg", title: "Film A" },
  });
  controller.accept(second);
  assert.equal(applied.length, 2);
  assert.equal(applied[1].view, second);
  assert.equal(applied[1].keepPoster, true);
  assert.equal(faded.length, 0);
  fakes.images[1].onload();
  assert.deepEqual(faded, [second]);
  assert.equal(failed.length, 0);

  const broken = view({
    poster: { id: "movie:10", url: "/posters/a3.jpg", title: "Film A" },
  });
  controller.accept(broken);
  fakes.images[2].onerror();
  assert.deepEqual(faded, [second]);
  assert.equal(failed.length, 0);
  assert.equal(applied.length, 3);
});

test("two films with the same name wait and fail like different titles", () => {
  const { fakes, controller, applied, failed } = setup();
  const older = view({
    poster: { id: "movie:841", url: "/posters/dune.jpg", title: "Dune" },
  });
  const remake = view({
    poster: { id: "movie:438631", url: "/posters/dune-2.jpg", title: "Dune" },
    facts: [["Runtime", "2 h 35"]],
  });
  assert.equal(shouldPlayPowerOn(older, remake), true);

  controller.accept(older);
  fakes.images[0].onload();
  controller.accept(remake);
  assert.equal(applied.length, 1);
  fakes.images[1].onload();
  assert.equal(applied.length, 2);
  assert.equal(applied[1].view, remake);
  assert.equal(applied[1].keepPoster, false);

  const third = view({
    poster: { id: "movie:999", url: "/posters/dune-3.jpg", title: "Dune" },
  });
  controller.accept(third);
  fakes.images[2].onerror();
  assert.deepEqual(failed, [third]);
});

test("a failed or slow other title shows the failure notice only while playing", () => {
  const { fakes, timers, controller, faded, failed } = setup();
  const first = view();
  controller.accept(first);
  fakes.images[0].onload();

  const bad = view({ poster: { url: "/posters/b.jpg", title: "Film B" } });
  controller.accept(bad);
  fakes.images[1].onerror();
  assert.deepEqual(failed, [bad]);
  assert.equal(faded.length, 0);

  const slow = view({ poster: { url: "/posters/c.jpg", title: "Film C" } });
  controller.accept(slow);
  assert.ok(timers.timers.some((timer) => timer.delay === 10000 && timer.active));
  timers.fire(10000);
  assert.deepEqual(failed, [bad, slow]);
  fakes.images[2].onload();
  assert.deepEqual(failed, [bad, slow]);

  const idleBad = view({
    state: "idle",
    marquee: "Previously shown",
    poster: { url: "/posters/d.jpg", title: "Film D" },
  });
  controller.accept(idleBad);
  fakes.images[3].onerror();
  assert.deepEqual(failed, [bad, slow, idleBad]);
});

test("a view without a poster or dark applies at once and cancels a load", () => {
  const { fakes, controller, applied } = setup();
  const first = view();
  controller.accept(first);
  fakes.images[0].onload();

  const loading = view({ poster: { url: "/posters/b.jpg", title: "Film B" } });
  controller.accept(loading);
  const dark = view({
    state: "dark",
    marquee: "",
    poster: null,
    message: null,
  });
  controller.accept(dark);
  assert.equal(applied.at(-1).view, dark);
  assert.equal(applied.at(-1).keepPoster, false);
  fakes.images[1].onload();

  const notice = view({
    state: "notice",
    marquee: "Welcome",
    poster: null,
    notice: { heading: "What are you watching?", lines: [], show_code: true },
  });
  controller.accept(notice);
  assert.equal(applied.at(-1).view, notice);
});

test("A, B, A keeps B loading out of the display", () => {
  const { fakes, controller, applied } = setup();
  const a = view();
  controller.accept(a);
  fakes.images[0].onload();
  assert.equal(applied.length, 1);

  const b = view({ poster: { url: "/posters/b.jpg", title: "Film B" } });
  controller.accept(b);
  assert.equal(applied.length, 1);
  controller.accept(a);
  assert.equal(applied.length, 2);
  assert.equal(applied[1].view, a);
  assert.equal(applied[1].keepPoster, true);
  fakes.images[1].onload();
  assert.equal(applied.length, 2);
  assert.equal(applied.at(-1).view, a);
});

test("a pause arriving while the poster loads replaces the waiting view", () => {
  const { fakes, controller, applied } = setup();
  const a = view();
  controller.accept(a);
  fakes.images[0].onload();

  const bPlaying = view({ poster: { url: "/posters/b.jpg", title: "Film B" } });
  controller.accept(bPlaying);
  const images = fakes.images.length;
  const bPaused = view({
    state: "intermission",
    marquee: "Intermission",
    poster: { url: "/posters/b.jpg", title: "Film B" },
  });
  controller.accept(bPaused);
  assert.equal(fakes.images.length, images);
  assert.equal(applied.length, 1);
  fakes.images[1].onload();
  assert.equal(applied.length, 2);
  assert.equal(applied[1].view, bPaused);
});
