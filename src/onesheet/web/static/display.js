/* Draw the display from the live views. */

import { openContentStream } from "./connection.js";
import {
  allowsPosterFailureNotice,
  createPosterLoader,
  createPosterState,
  decidePoster,
  POSTER_RETRY_MS,
  posterFailureState,
  qrCodeUrl,
  shouldPlayPowerOn,
} from "./display_logic.js";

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
const askElement = display.querySelector(".ask");
const askQr = display.querySelector(".ask__qr");
const askQuestion = display.querySelector(".ask__question");
const askDetail = display.querySelector(".ask__detail");

let previousView = null;
let currentView = null;
let posterState = createPosterState();
let retryTimerId = null;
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
  if (view.show_code) noticeQr.src = qrCodeUrl(view.companion_address);
  noticeLines.replaceChildren(...notice.lines.map(createNoticeLine));
  noticeElement.hidden = false;
}

function showPoster(poster) {
  posterElement.src = poster.url;
  posterElement.alt = poster.title;
  posterElement.hidden = false;
  noticeElement.hidden = true;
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

function showPosterFailure(title) {
  posterElement.hidden = true;
  noticeHeading.textContent = title;
  noticeQr.hidden = true;
  noticeLines.replaceChildren();
  noticeElement.hidden = false;
}

function clearPosterRetry() {
  if (retryTimerId !== null) {
    window.clearTimeout(retryTimerId);
    retryTimerId = null;
  }
}

function retryPoster(url) {
  const view = currentView;
  if (view === null || view.poster === null || view.poster.url !== url) return;
  const decision = decidePoster(posterState, view.poster, Date.now());
  if (decision.action === "load") {
    posterState = decision.state;
    startPosterLoad(view.poster);
  } else if (decision.action === "failure") {
    schedulePosterRetry(url);
  }
}

function schedulePosterRetry(url) {
  clearPosterRetry();
  retryTimerId = window.setTimeout(() => {
    retryTimerId = null;
    retryPoster(url);
  }, POSTER_RETRY_MS);
}

function startPosterLoad(poster) {
  posterLoader.load(poster, {
    onLoaded() {
      clearPosterRetry();
      posterState = {
        ...posterState,
        shownUrl: poster.url,
        pendingUrl: null,
        failedUrl: null,
        failedAt: null,
      };
      showPoster(poster);
    },
    onFailed() {
      posterState = posterFailureState(posterState, poster);
      if (allowsPosterFailureNotice(currentView)) {
        showPosterFailure(poster.title);
      }
      schedulePosterRetry(poster.url);
    },
  });
}

function handlePosterFailure(poster) {
  if (allowsPosterFailureNotice(currentView)) showPosterFailure(poster.title);
  if (retryTimerId === null) schedulePosterRetry(poster.url);
}

function renderPoster(view) {
  if (view.poster === null) {
    clearPosterRetry();
    posterLoader.invalidate();
    posterState = createPosterState();
    posterElement.hidden = true;
    renderNotice(view);
    return;
  }
  const poster = view.poster;
  const decision = decidePoster(posterState, poster);
  if (decision.action === "keep") {
    clearPosterRetry();
    if (posterState.pendingUrl !== null) posterLoader.invalidate();
    posterState = decision.state;
    posterElement.hidden = false;
    noticeElement.hidden = true;
    return;
  }
  if (decision.action === "wait") return;
  if (decision.action === "failure") {
    handlePosterFailure(poster);
    return;
  }
  clearPosterRetry();
  posterState = decision.state;
  startPosterLoad(poster);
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

function replayPowerOn() {
  display.classList.remove("is-powering-on");
  void display.offsetWidth;
  display.classList.add("is-powering-on");
}

function applyView(view) {
  currentView = view;
  display.dataset.state = view.state;
  renderMarquee(view.marquee);
  renderPoster(view);
  renderFooter(view);
  if (view.state === "dark") {
    display.classList.remove("is-powering-on");
  } else if (shouldPlayPowerOn(previousView, view)) {
    replayPowerOn();
  }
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
