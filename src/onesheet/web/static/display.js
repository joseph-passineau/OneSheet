/* Draw the display from the live views. */

import { createVersionGuard, openContentStream, readPageVersion } from "./connection.js";
import {
  createDisplayController,
  createPosterLoader,
  displayFlags,
  displayScale,
  POSTER_FADE_MS,
  qrCodeUrl,
  rotationDegrees,
  shouldPlayPowerOn,
} from "./display_logic.js";

const EMPTY_LINE = "";

const display = document.querySelector(".display");
const screenArea = document.querySelector(".screen");
const marqueeLine = display.querySelector(".marquee__line");
const marqueeText = display.querySelector(".marquee__text");
const posterStack = display.querySelector(".poster-stack");
const posterFront = display.querySelector(".poster--front");
const posterBack = display.querySelector(".poster--back");
const noticeElement = display.querySelector(".notice");
const noticeHeading = display.querySelector(".notice__heading");
const noticeQr = display.querySelector(".notice__qr");
const noticeLines = display.querySelector(".notice__lines");
const factsElement = display.querySelector(".facts");
const progressElement = display.querySelector(".progress");
const messageElement = display.querySelector(".message");
const messageText = display.querySelector(".message__text");
const askElement = display.querySelector(".ask");
const askQr = display.querySelector(".ask__qr");
const askQuestion = display.querySelector(".ask__question");
const askDetail = display.querySelector(".ask__detail");

let previousView = null;
let activePoster = posterFront;
let inactivePoster = posterBack;
let fadeTimerId = null;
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

function currentRotation() {
  return display.dataset.rotation ?? "none";
}

function fitDisplay() {
  const scale = displayScale(currentRotation(), screenArea.clientWidth, screenArea.clientHeight);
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

function createNoticeCode(code) {
  const element = createElement("strong", code);
  element.className = "notice__code";
  return element;
}

function createNoticeLine(line) {
  const paragraph = createElement("p", line.text);
  if (line.address !== null && line.address !== undefined) {
    paragraph.append(createElement("strong", line.address));
  }
  if (line.code !== null && line.code !== undefined) {
    paragraph.append(createNoticeCode(line.code));
  }
  return paragraph;
}

function renderNotice(view) {
  const notice = view.notice;
  if (notice === null || notice === undefined) {
    noticeElement.hidden = true;
    return;
  }
  noticeHeading.textContent = notice.heading;
  noticeQr.hidden = !view.show_code;
  if (view.show_code) noticeQr.src = qrCodeUrl(view.companion_address);
  noticeLines.replaceChildren(...notice.lines.map(createNoticeLine));
  noticeElement.hidden = false;
}

function clearFadeTimer() {
  if (fadeTimerId !== null) {
    window.clearTimeout(fadeTimerId);
    fadeTimerId = null;
  }
}

function hidePoster() {
  clearFadeTimer();
  posterStack.classList.remove("is-fading");
  posterStack.hidden = true;
  activePoster.hidden = true;
  inactivePoster.hidden = true;
}

function showPoster(poster) {
  clearFadeTimer();
  posterStack.classList.remove("is-fading");
  activePoster.src = poster.url;
  activePoster.alt = poster.title;
  activePoster.style.opacity = "1";
  activePoster.style.zIndex = "1";
  activePoster.hidden = false;
  inactivePoster.hidden = true;
  inactivePoster.style.opacity = "0";
  posterStack.hidden = false;
  noticeElement.hidden = true;
}

function fadeToPoster(poster) {
  clearFadeTimer();
  const outgoing = activePoster;
  const incoming = inactivePoster;
  posterStack.classList.remove("is-fading");
  incoming.src = poster.url;
  incoming.alt = poster.title;
  incoming.style.opacity = "0";
  incoming.style.zIndex = "2";
  outgoing.style.zIndex = "1";
  incoming.hidden = false;
  outgoing.hidden = false;
  posterStack.hidden = false;
  noticeElement.hidden = true;
  void incoming.offsetWidth;
  posterStack.classList.add("is-fading");
  incoming.style.opacity = "1";
  activePoster = incoming;
  inactivePoster = outgoing;
  fadeTimerId = window.setTimeout(() => {
    fadeTimerId = null;
    posterStack.classList.remove("is-fading");
    activePoster.style.opacity = "1";
    inactivePoster.hidden = true;
    inactivePoster.style.opacity = "0";
  }, POSTER_FADE_MS);
}

function showPosterFailure(title) {
  hidePoster();
  noticeHeading.textContent = title;
  noticeQr.hidden = true;
  noticeLines.replaceChildren();
  noticeElement.hidden = false;
}

function renderFooter(view) {
  const factElements = view.facts.map(createFact);
  const hasAsk = view.ask !== null && view.ask !== undefined;
  factsElement.replaceChildren(...factElements);
  factsElement.hidden = factElements.length === 0 || hasAsk;
  messageText.textContent = view.message ?? EMPTY_LINE;
  messageElement.hidden = !view.message;
  progressElement.hidden = view.progress === null || view.progress === undefined;
  progressElement.style.setProperty("--progress", view.progress ?? 0);
  showAsk(view);
}

function showAsk(view) {
  if (view.ask === null || view.ask === undefined) {
    askElement.hidden = true;
    return;
  }
  askQuestion.textContent = view.ask.question;
  askDetail.textContent = view.ask.detail;
  askQr.src = qrCodeUrl(view.companion_address);
  askElement.hidden = false;
}

function replayPowerOn() {
  display.classList.remove("is-powering-on");
  void display.offsetWidth;
  display.classList.add("is-powering-on");
}

function updateDisplayState(view) {
  display.dataset.state = view.state;
  const rotation = view.rotation ?? "none";
  const rotationChanged = display.dataset.rotation !== rotation;
  display.dataset.rotation = rotation;
  display.style.setProperty("--rotation", `${rotationDegrees(rotation)}deg`);
  const flags = displayFlags(view);
  display.classList.toggle("is-dimmed", flags.dimmed);
  display.classList.toggle("is-shift-off", !flags.shift);
  renderMarquee(view.marquee);
  renderFooter(view);
  if (rotationChanged) fitDisplay();
}

function finishApply(view, previous) {
  if (view.state === "dark") {
    display.classList.remove("is-powering-on");
  } else if (shouldPlayPowerOn(previous, view)) {
    replayPowerOn();
  }
  previousView = view;
}

function applyView(view, { keepPoster }) {
  const previous = previousView;
  updateDisplayState(view);
  if (!keepPoster) {
    if (view.poster !== null && view.poster !== undefined) {
      showPoster(view.poster);
    } else {
      hidePoster();
      renderNotice(view);
    }
  }
  finishApply(view, previous);
}

function applyFailure(view) {
  const previous = previousView;
  updateDisplayState(view);
  showPosterFailure(view.poster.title);
  finishApply(view, previous);
}

const controller = createDisplayController({
  loader: posterLoader,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
  cancel: (id) => window.clearTimeout(id),
  onApply: applyView,
  onFade: (view) => fadeToPoster(view.poster),
  onFailure: applyFailure,
});

function fitWhenFontLoads() {
  if (typeof document.fonts === "undefined") return;
  document.fonts.ready.then(fitMarquee);
  document.fonts.addEventListener("loadingdone", fitMarquee);
}

new ResizeObserver(fitDisplay).observe(screenArea);
fitWhenFontLoads();
fitDisplay();
const versionGuard = createVersionGuard({
  pageVersion: readPageVersion(),
  reload: () => window.location.reload(),
});
openContentStream({
  createSource: () => new EventSource("/events/display"),
  onView: (view) => {
    if (versionGuard.check(view)) return;
    controller.accept(view);
  },
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
