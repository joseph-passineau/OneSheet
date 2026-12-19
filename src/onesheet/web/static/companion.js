/* The companion page: screens, start and live updates. */

import { openContentStream } from "./connection.js";
import { setAllButtonsDisabled } from "./elements.js";
import { createHistoryScreen } from "./history.js";
import { createNowScreen } from "./now.js";
import { createPicker } from "./pick.js";
import { createSettingsMenu } from "./settings.js";
import { createIdleSettingsScreen } from "./settings_idle.js";
import { createPlayingSettingsScreen } from "./settings_playing.js";
import { createProtectionSettingsScreen } from "./settings_protection.js";

const SCREEN_NAMES = new Set([
  "now",
  "search",
  "settings",
  "settings-playing",
  "settings-idle",
  "settings-history",
  "settings-history-clear",
  "settings-protection",
  "about",
]);
const DISPLAY_SCREENS = new Set(["now", "search"]);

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
const settingsMenu = createSettingsMenu({
  companion,
  errorElement: companion.querySelector(".settings-menu-error"),
});
const idleSettings = createIdleSettingsScreen({
  companion,
  errorElement: companion.querySelector(".idle-error"),
});
const playingSettings = createPlayingSettingsScreen({
  companion,
  errorElement: companion.querySelector(".playing-error"),
});
const protectionSettings = createProtectionSettingsScreen({
  companion,
  errorElement: companion.querySelector(".protection-error"),
});
const historyScreen = createHistoryScreen({
  elements: {
    list: companion.querySelector(".history"),
    empty: companion.querySelector(".history-empty"),
    clearButton: companion.querySelector(".clear-history"),
    undoBar: companion.querySelector(".undo"),
    undoText: companion.querySelector(".undo__text"),
    undoButton: companion.querySelector(".undo-button"),
    error: companion.querySelector(".history-error"),
    clearHeading: companion.querySelector(".clear-heading"),
    clearConfirm: companion.querySelector(".clear-history-confirm"),
  },
  navigate: (hash) => {
    window.location.hash = hash;
  },
});

function showCurrentTab(id) {
  const tab = DISPLAY_SCREENS.has(id) ? "now" : "settings";
  for (const link of companion.querySelectorAll(".tabs a")) {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
}

function loadScreenValues(id) {
  if (id === "settings") void settingsMenu.load();
  else if (id === "settings-playing") void playingSettings.load();
  else if (id === "settings-idle") void idleSettings.load();
  else if (id === "settings-history" || id === "settings-history-clear") {
    void historyScreen.load();
  } else if (id === "settings-protection") void protectionSettings.load();
}

function showScreen() {
  const requested = window.location.hash.slice(1);
  const id = SCREEN_NAMES.has(requested) ? requested : "now";
  if (id !== requested) window.history.replaceState(null, "", `#${id}`);
  for (const section of companion.querySelectorAll("[data-screen]")) {
    section.hidden = section.dataset.screen !== id;
    section.scrollTop = 0;
  }
  showCurrentTab(id);
  if (id === "search") searchField.focus();
  loadScreenValues(id);
}

searchField.addEventListener("input", () => picker.input(searchField.value));
window.addEventListener("hashchange", showScreen);
showScreen();
openContentStream({
  createSource: () => new EventSource("/events/companion"),
  onView: nowScreen.renderNow,
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
