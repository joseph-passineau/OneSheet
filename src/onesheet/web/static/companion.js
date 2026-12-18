/* The companion page: see the display and pick a title from a phone. */

import { openContentStream } from "./connection.js";
import { createSearchController } from "./search.js";

const SCREEN_NAMES = new Set(["now", "search", "about"]);
const ACTION_URLS = {
  pause: "/api/pick/pause",
  resume: "/api/pick/resume",
  end: "/api/pick/end",
};
const NOW_BUTTONS = {
  detected: [{ label: "Pick another title", href: "#search" }],
  manual: [
    { label: "Pause", action: "pause", primary: true },
    { label: "It's over", action: "end" },
    { label: "Pick another title", href: "#search" },
  ],
  paused: [
    { label: "Resume", action: "resume", primary: true },
    { label: "It's over", action: "end" },
    { label: "Pick another title", href: "#search" },
  ],
  unknown: [{ label: "Pick a title", href: "#search", primary: true }],
  nothing: [{ label: "Pick a title", href: "#search", primary: true }],
  near: [{ label: "None of these, search", href: "#search" }],
};
const CURRENT_KINDS = new Set(["detected", "manual", "paused"]);
const CHANGE_ERROR = "The change could not be sent. Try again.";
const SEARCH_ERROR = "Could not search for a title. Try again.";

const companion = document.querySelector(".companion");
const nowContent = companion.querySelector(".now-content");
const nowError = companion.querySelector(".now-error");
const searchField = companion.querySelector(".search");
const searchResults = companion.querySelector(".search-results");
const searchNoResults = companion.querySelector(".no-results");
const searchError = companion.querySelector(".search-error");

let busy = false;

function createElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = text;
  return element;
}

function posterNode(url, className) {
  if (url) {
    const image = document.createElement("img");
    image.src = url;
    image.alt = "";
    if (className) image.className = className;
    return image;
  }
  return createElement("span", "no-poster", "");
}

function sentence(error, fallback) {
  if (error instanceof Error && error.message.trim().endsWith(".")) {
    return error.message.trim();
  }
  return fallback;
}

async function responseError(response, fallback) {
  try {
    const body = await response.json();
    if (typeof body.detail === "string" && body.detail.trim()) return body.detail;
    return fallback;
  } catch {
    return fallback;
  }
}

async function sendChange(url, body) {
  const options = { method: "POST" };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(await responseError(response, CHANGE_ERROR));
  return response;
}

function setAllButtonsDisabled(disabled) {
  const buttons = companion.querySelectorAll("button.button, button.result");
  for (const button of buttons) button.disabled = disabled;
}

function linesParagraph(lines) {
  const paragraph = createElement("p");
  lines.forEach((line, index) => {
    if (index > 0) paragraph.append(document.createElement("br"));
    paragraph.append(document.createTextNode(line));
  });
  return paragraph;
}

function currentBlock(view) {
  const article = createElement("article", "current");
  const info = createElement("div");
  article.append(posterNode(view.poster_url));
  info.append(createElement("h2", null, view.title));
  if (view.meta) info.append(createElement("p", null, view.meta));
  if (view.lines.length) info.append(linesParagraph(view.lines));
  article.append(info);
  return article;
}

function nothingBlock(view) {
  const article = createElement("article", "current");
  const info = createElement("div");
  for (const line of view.lines) info.append(createElement("p", null, line));
  article.append(info);
  return article;
}

function questionBlock(view) {
  const article = createElement("article", "question");
  if (view.heading) article.append(createElement("h2", null, view.heading));
  for (const line of view.lines) article.append(createElement("p", null, line));
  return article;
}

function nearBlock(view) {
  const container = createElement("div");
  if (view.heading) container.append(createElement("h2", null, view.heading));
  for (const line of view.lines) container.append(createElement("p", null, line));
  const list = createElement("ul", "results");
  for (const suggestion of view.suggestions) {
    list.append(optionItem(suggestion, nowError));
  }
  container.append(list);
  return container;
}

function renderNow(view) {
  nowContent.replaceChildren();
  nowError.hidden = true;
  if (CURRENT_KINDS.has(view.kind)) {
    nowContent.append(currentBlock(view));
  } else if (view.kind === "near") {
    nowContent.append(nearBlock(view));
  } else if (view.kind === "nothing") {
    nowContent.append(nothingBlock(view));
  } else {
    nowContent.append(questionBlock(view));
  }
  const buttons = NOW_BUTTONS[view.kind] ?? [];
  for (const spec of buttons) nowContent.append(buildButton(spec));
  if (view.hint) nowContent.append(createElement("p", "hint", view.hint));
  if (busy) setAllButtonsDisabled(true);
}

function buildButton(spec) {
  if (spec.href) {
    const link = createElement("a", spec.primary ? "button button--primary" : "button", spec.label);
    link.href = spec.href;
    return link;
  }
  const button = createElement(
    "button",
    spec.primary ? "button button--primary" : "button",
    spec.label,
  );
  button.type = "button";
  button.disabled = busy;
  button.addEventListener("click", () => runAction(button, spec.action));
  return button;
}

async function runAction(button, action) {
  if (busy) return;
  busy = true;
  setAllButtonsDisabled(true);
  button.disabled = true;
  nowError.hidden = true;
  try {
    await sendChange(ACTION_URLS[action]);
  } catch (error) {
    nowError.textContent = sentence(error, CHANGE_ERROR);
    nowError.hidden = false;
  } finally {
    busy = false;
    setAllButtonsDisabled(false);
  }
}

async function pickOption(button, option, errorElement) {
  if (busy) return;
  busy = true;
  setAllButtonsDisabled(true);
  button.disabled = true;
  errorElement.hidden = true;
  try {
    await sendChange("/api/pick", { kind: option.kind, tmdb_id: option.tmdb_id });
    searchField.value = "";
    searchController.input("");
    window.location.hash = "#now";
  } catch (error) {
    errorElement.textContent = sentence(error, CHANGE_ERROR);
    errorElement.hidden = false;
  } finally {
    busy = false;
    setAllButtonsDisabled(false);
  }
}

function optionItem(option, errorElement) {
  const item = createElement("li");
  const button = createElement("button", "result");
  button.type = "button";
  button.disabled = busy;
  const name = createElement("b", null, option.name);
  const label = createElement("span");
  label.append(name, document.createTextNode(option.meta));
  button.append(posterNode(option.poster_url), label);
  button.addEventListener("click", () => pickOption(button, option, errorElement));
  item.append(button);
  return item;
}

function renderSearchResults(results, errorElement) {
  searchError.hidden = true;
  searchResults.replaceChildren(...results.map((item) => optionItem(item, errorElement)));
  searchNoResults.hidden = results.length > 0;
}

function showSearchError(error) {
  searchResults.replaceChildren();
  searchNoResults.hidden = true;
  searchError.textContent = sentence(error, SEARCH_ERROR);
  searchError.hidden = false;
}

function clearSearch() {
  searchResults.replaceChildren();
  searchNoResults.hidden = true;
  searchError.hidden = true;
}

async function requestSearch(term) {
  const response = await fetch(`/api/search?name=${encodeURIComponent(term)}`);
  if (!response.ok) throw new Error(await responseError(response, SEARCH_ERROR));
  return response.json();
}

function showScreen() {
  const requested = window.location.hash.slice(1);
  const id = SCREEN_NAMES.has(requested) ? requested : "now";
  if (id !== requested) window.history.replaceState(null, "", "#now");
  for (const section of companion.querySelectorAll("[data-screen]")) {
    section.hidden = section.dataset.screen !== id;
    section.scrollTop = 0;
  }
  if (id === "search") searchField.focus();
}

const searchController = createSearchController({
  search: requestSearch,
  onResults: (results) => renderSearchResults(results, searchError),
  onError: (error) => showSearchError(error),
  onClear: clearSearch,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
  cancel: (timerId) => window.clearTimeout(timerId),
});

searchField.addEventListener("input", () => searchController.input(searchField.value));
window.addEventListener("hashchange", showScreen);
showScreen();
openContentStream({
  createSource: () => new EventSource("/events/companion"),
  onView: renderNow,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
