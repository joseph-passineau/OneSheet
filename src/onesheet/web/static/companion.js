/* The companion page: screens, start and live updates. */

import { createVersionGuard, openContentStream, readPageVersion } from "./connection.js";
import { createDiagnosticsScreen } from "./diagnostics.js";
import { setAllButtonsDisabled } from "./elements.js";
import { createHistoryScreen } from "./history.js";
import { createNowScreen } from "./now.js";
import { createPicker } from "./pick.js";
import { createSettingsMenu } from "./settings.js";
import { createAccessSettingsScreen } from "./settings_access.js";
import { createIdleSettingsScreen } from "./settings_idle.js";
import { createPlayersSettingsScreen } from "./settings_players.js";
import { createPlayingSettingsScreen } from "./settings_playing.js";
import { createProtectionSettingsScreen } from "./settings_protection.js";
import { createScreenSettingsScreen } from "./settings_screen.js";
import { createUpdatesScreen } from "./settings_updates.js";
import { createSetupFlow } from "./setup_flow.js";
import { SETUP_SCREEN_IDS } from "./setup_state.js";

const SCREEN_NAMES = new Set(
  "now search settings settings-playing settings-idle settings-history settings-history-clear settings-protection settings-screen settings-players settings-access settings-updates diagnostics pin about".split(
    " ",
  ),
);
const DISPLAY_SCREENS = new Set(["now", "search"]);
const SETUP_SCREENS = new Set(Object.values(SETUP_SCREEN_IDS));

const companion = document.querySelector(".companion");
const tabs = companion.querySelector(".tabs");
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

function screenWithError(create, selector) {
  return create({ companion, errorElement: companion.querySelector(selector) });
}

const settingsMenu = screenWithError(createSettingsMenu, ".settings-menu-error");
const idleSettings = screenWithError(createIdleSettingsScreen, ".idle-error");
const playingSettings = screenWithError(createPlayingSettingsScreen, ".playing-error");
const protectionSettings = screenWithError(createProtectionSettingsScreen, ".protection-error");
const screenSettings = screenWithError(createScreenSettingsScreen, ".screen-error");
const playersSettings = screenWithError(createPlayersSettingsScreen, ".players-error");
const accessSettings = screenWithError(createAccessSettingsScreen, ".access-error");
const updatesScreen = screenWithError(createUpdatesScreen, ".updates-error");
const diagnosticsScreen = screenWithError(createDiagnosticsScreen, ".diagnostics-error");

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

function displayOnlyScreen(id) {
  for (const section of companion.querySelectorAll("[data-screen]")) {
    section.hidden = section.dataset.screen !== id;
    section.scrollTop = 0;
  }
}

function showCurrentTab(id) {
  const tab = DISPLAY_SCREENS.has(id) ? "now" : "settings";
  for (const link of companion.querySelectorAll(".tabs a")) {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  }
}

const SCREEN_LOADERS = {
  settings: settingsMenu,
  "settings-playing": playingSettings,
  "settings-idle": idleSettings,
  "settings-history": historyScreen,
  "settings-history-clear": historyScreen,
  "settings-protection": protectionSettings,
  "settings-screen": screenSettings,
  "settings-players": playersSettings,
  "settings-access": accessSettings,
  "settings-updates": updatesScreen,
  diagnostics: diagnosticsScreen,
};

function loadScreenValues(id) {
  const loader = SCREEN_LOADERS[id];
  if (loader) void loader.load();
}

function showNormalScreen(requested) {
  const id = SCREEN_NAMES.has(requested) && !SETUP_SCREENS.has(requested) ? requested : "now";
  if (id !== requested) window.history.replaceState(null, "", `#${id}`);
  if (tabs) tabs.hidden = false;
  displayOnlyScreen(id);
  showCurrentTab(id);
  if (id === "search") searchField.focus();
  loadScreenValues(id);
}

function showScreen() {
  const requested = window.location.hash.slice(1);
  if (!setupFlow.active) {
    showNormalScreen(requested);
    return;
  }
  if (tabs) tabs.hidden = true;
  setupFlow.showSetupScreen(requested);
}

const setupFlow = createSetupFlow({ companion, tabs, displayOnlyScreen, showScreen });

searchField.addEventListener("input", () => picker.input(searchField.value));
window.addEventListener("hashchange", showScreen);
if (tabs) tabs.hidden = true;

function isEditingField() {
  const active = document.activeElement;
  return Boolean(active?.matches?.("input, textarea, select, [contenteditable='true']"));
}

const versionGuard = createVersionGuard({
  pageVersion: readPageVersion(),
  reload: () => window.location.reload(),
  editing: isEditingField,
});
document.addEventListener?.("focusout", () => {
  window.setTimeout(() => versionGuard.leaveField(), 0);
});

void setupFlow.startSetup();
openContentStream({
  createSource: () => new EventSource("/events/companion"),
  onView: (view) => {
    if (versionGuard.check(view)) return;
    nowScreen.renderNow(view);
  },
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
