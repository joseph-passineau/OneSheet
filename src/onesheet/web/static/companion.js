/* The companion page: screens, start and live updates. */

import { openContentStream } from "./connection.js";
import { setAllButtonsDisabled } from "./elements.js";
import { createNowScreen } from "./now.js";
import { createPicker } from "./pick.js";

const SCREEN_NAMES = new Set(["now", "search", "about"]);

const companion = document.querySelector(".companion");
const nowContent = companion.querySelector(".now-content");
const nowError = companion.querySelector(".now-error");
const searchField = companion.querySelector(".search");
const searchResults = companion.querySelector(".search-results");
const searchNoResults = companion.querySelector(".no-results");
const searchError = companion.querySelector(".search-error");

let busy = false;

function isBusy() {
  return busy;
}

function setBusy(value) {
  busy = value;
  setAllButtonsDisabled(companion, value);
}

const picker = createPicker({
  searchField,
  searchResults,
  searchNoResults,
  searchError,
  isBusy,
  setBusy,
});
const nowScreen = createNowScreen({
  companion,
  nowContent,
  nowError,
  isBusy,
  setBusy,
  optionItem: picker.optionItem,
});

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

searchField.addEventListener("input", () => picker.input(searchField.value));
window.addEventListener("hashchange", showScreen);
showScreen();
openContentStream({
  createSource: () => new EventSource("/events/companion"),
  onView: nowScreen.renderNow,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
