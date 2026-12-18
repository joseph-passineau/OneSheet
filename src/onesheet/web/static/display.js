/* Draw the display from the live views. */

import { openContentStream } from "./connection.js";
import { createPosterLoader, shouldPlayPowerOn } from "./display_logic.js";

const DISPLAY_WIDTH = 1080;
const DISPLAY_HEIGHT = 1920;
const EMPTY_LINE = "";

const display = document.querySelector(".display");
const screenArea = document.querySelector(".screen");
const marqueeLine = display.querySelector(".marquee__line");
const marqueeText = display.querySelector(".marquee__text");
const posterElement = display.querySelector(".poster");
const noticeElement = display.querySelector(".notice");
const noticeHeading = display.querySelector(".notice__heading");
const noticeQr = display.querySelector(".notice__qr");
const noticeLines = display.querySelector(".notice__lines");
const factsElement = display.querySelector(".facts");
const progressElement = display.querySelector(".progress");
const messageElement = display.querySelector(".message");
const messageText = display.querySelector(".message__text");

let previousView = null;
let shownPosterUrl = null;
let pendingPosterUrl = null;
let failedPosterUrl = null;
const posterLoader = createPosterLoader(() => new Image());

function createElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

/* Long labels, such as translations, shrink to stay inside the marquee. */
function fitMarquee() {
  marqueeLine.style.setProperty("--marquee-fit", 1);
  if (marqueeText.offsetWidth === 0) return;
  marqueeLine.style.setProperty(
    "--marquee-fit",
    Math.min(1, marqueeLine.clientWidth / marqueeText.offsetWidth),
  );
}

function fitDisplay() {
  const scale = Math.min(
    screenArea.clientWidth / DISPLAY_WIDTH,
    screenArea.clientHeight / DISPLAY_HEIGHT,
  );
  display.style.setProperty("--scale", scale);
  fitMarquee();
}

function renderMarquee(label) {
  marqueeText.textContent = label;
  fitMarquee();
}

function createFact([name, value]) {
  const fact = document.createElement("div");
  fact.append(createElement("dt", name), createElement("dd", value));
  return fact;
}

function createNoticeLine(line) {
  const paragraph = createElement("p", line.text);
  if (line.address !== null && line.address !== undefined) {
    paragraph.append(createElement("strong", line.address));
  }
  return paragraph;
}

function renderNotice(view) {
  const notice = view.notice;
  if (notice === null) {
    noticeElement.hidden = true;
    return;
  }
  noticeHeading.textContent = notice.heading;
  noticeQr.hidden = !view.show_code;
  noticeLines.replaceChildren(...notice.lines.map(createNoticeLine));
  noticeElement.hidden = false;
}

function showPoster(poster) {
  posterElement.src = poster.url;
  posterElement.alt = poster.title;
  posterElement.hidden = false;
  noticeElement.hidden = true;
}

function showPosterFailure(title) {
  posterElement.hidden = true;
  noticeHeading.textContent = title;
  noticeQr.hidden = true;
  noticeLines.replaceChildren();
  noticeElement.hidden = false;
}

function startPosterLoad(poster) {
  pendingPosterUrl = poster.url;
  posterLoader.load(poster, {
    onLoaded() {
      pendingPosterUrl = null;
      failedPosterUrl = null;
      shownPosterUrl = poster.url;
      showPoster(poster);
    },
    onFailed() {
      pendingPosterUrl = null;
      shownPosterUrl = null;
      failedPosterUrl = poster.url;
      showPosterFailure(poster.title);
    },
  });
}

function renderPoster(view) {
  if (view.poster === null) {
    posterLoader.invalidate();
    shownPosterUrl = null;
    pendingPosterUrl = null;
    failedPosterUrl = null;
    posterElement.hidden = true;
    renderNotice(view);
    return;
  }
  const poster = view.poster;
  if (poster.url === shownPosterUrl) {
    posterElement.hidden = false;
    noticeElement.hidden = true;
    return;
  }
  if (poster.url === pendingPosterUrl) return;
  if (poster.url === failedPosterUrl) {
    showPosterFailure(poster.title);
    return;
  }
  startPosterLoad(poster);
}

function renderFooter(view) {
  const factElements = view.facts.map(createFact);
  factsElement.replaceChildren(...factElements);
  factsElement.hidden = factElements.length === 0;
  messageText.textContent = view.message ?? EMPTY_LINE;
  messageElement.hidden = !view.message;
  progressElement.hidden = view.progress === null || view.progress === undefined;
  progressElement.style.setProperty("--progress", view.progress ?? 0);
}

function replayPowerOn() {
  display.classList.remove("is-powering-on");
  void display.offsetWidth;
  display.classList.add("is-powering-on");
}

function applyView(view) {
  display.dataset.state = view.state;
  renderMarquee(view.marquee);
  renderPoster(view);
  renderFooter(view);
  if (shouldPlayPowerOn(previousView, view)) replayPowerOn();
  previousView = view;
}

function fitWhenFontLoads() {
  if (typeof document.fonts === "undefined") return;
  document.fonts.ready.then(fitMarquee);
  document.fonts.addEventListener("loadingdone", fitMarquee);
}

new ResizeObserver(fitDisplay).observe(screenArea);
fitWhenFontLoads();
fitDisplay();
openContentStream({
  createSource: () => new EventSource("/events/display"),
  onView: applyView,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
