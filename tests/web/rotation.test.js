import assert from "node:assert/strict";
import { test } from "node:test";

import {
  displayScale,
  rotationDegrees,
  shouldPlayPowerOn,
} from "../../src/onesheet/web/static/display_logic.js";

const LANDSCAPE = [1920, 1080];
const PORTRAIT = [1080, 1920];

test("each rotation turns by the right angle", () => {
  assert.equal(rotationDegrees("none"), 0);
  assert.equal(rotationDegrees("right"), 90);
  assert.equal(rotationDegrees("left"), 270);
  assert.equal(rotationDegrees("half"), 180);
  assert.equal(rotationDegrees(undefined), 0);
});

test("the display fits a 1920 x 1080 window in each direction", () => {
  assert.equal(displayScale("none", ...LANDSCAPE), 0.5625);
  assert.equal(displayScale("right", ...LANDSCAPE), 1);
  assert.equal(displayScale("left", ...LANDSCAPE), 1);
  assert.equal(displayScale("half", ...LANDSCAPE), 0.5625);
});

test("the display fits a 1080 x 1920 window in each direction", () => {
  assert.equal(displayScale("none", ...PORTRAIT), 1);
  assert.equal(displayScale("right", ...PORTRAIT), 0.5625);
  assert.equal(displayScale("left", ...PORTRAIT), 0.5625);
  assert.equal(displayScale("half", ...PORTRAIT), 1);
});

test("with right and left the window width gives the height of the display", () => {
  assert.equal(displayScale("right", 960, 2000), 960 / 1920);
  assert.equal(displayScale("left", 960, 2000), 960 / 1920);
});

test("a rotation change applies without the power-on effect", () => {
  const view = {
    state: "now-playing",
    marquee: "Now playing",
    poster: { id: "movie:10", url: "/posters/a.jpg", title: "Film A" },
  };
  assert.equal(
    shouldPlayPowerOn({ ...view, rotation: "none" }, { ...view, rotation: "right" }),
    false,
  );
});
