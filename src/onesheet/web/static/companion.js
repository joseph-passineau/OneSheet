/* The companion page: screens, start and live updates. */

import { createVersionGuard, openContentStream, readPageVersion } from "./connection.js";
import { createDiagnosticsScreen } from "./diagnostics.js";
import { setAllButtonsDisabled, setUnauthorizedHandler } from "./elements.js";
import { createHistoryScreen } from "./history.js";
import { createNowScreen } from "./now.js";
import { createPicker } from "./pick.js";
import { createPinScreen } from "./pin_screen.js";
import { createSettingsMenu } from "./settings.js";
import { createAccessSettingsScreen } from "./settings_access.js";
import { createIdleSettingsScreen } from "./settings_idle.js";
import { createPlayersSettingsScreen } from "./settings_players.js";
import { createPlayingSettingsScreen } from "./settings_playing.js";
import { createProtectionSettingsScreen } from "./settings_protection.js";
import { createScreenSettingsScreen } from "./settings_screen.js";
import { createUpdatesScreen } from "./settings_updates.js";
import { createSetupController } from "./setup.js";
import { SETUP_SCREEN_IDS, setupScreenId, setupStepForScreen } from "./setup_state.js";

const SCREEN_NAMES = new Set([
  "now",
  "search",
  "settings",
  "settings-playing",
  "settings-idle",
  "settings-history",
  "settings-history-clear",
  "settings-protection",
  "settings-screen",
  "settings-players",
  "settings-access",
  "settings-updates",
  "diagnostics",
  "pin",
  "about",
]);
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
let setupActive = false;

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
const screenSettings = createScreenSettingsScreen({
  companion,
  errorElement: companion.querySelector(".screen-error"),
});
const playersSettings = createPlayersSettingsScreen({
  companion,
  errorElement: companion.querySelector(".players-error"),
});
const accessSettings = createAccessSettingsScreen({
  companion,
  errorElement: companion.querySelector(".access-error"),
});
const updatesScreen = createUpdatesScreen({
  companion,
  errorElement: companion.querySelector(".updates-error"),
});
const diagnosticsScreen = createDiagnosticsScreen({
  companion,
  errorElement: companion.querySelector(".diagnostics-error"),
});
let pendingPinHash = "#settings";
const pinScreen = createPinScreen({
  companion,
  onRequest: () => {
    window.history.replaceState(null, "", "#pin");
    showScreen();
  },
  onOpened: (hash) => {
    window.history.replaceState(null, "", hash);
    showScreen();
  },
});
setUnauthorizedHandler(() => {
  if (setupActive) return;
  const current = window.location.hash.slice(1);
  const target = current && current !== "pin" ? `#${current}` : pendingPinHash;
  pendingPinHash = target;
  pinScreen.requestPage(target);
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

function showSetupStep(step) {
  const screenId = setupScreenId(step);
  if (window.location.hash !== `#${screenId}`) {
    window.history.replaceState(null, "", `#${screenId}`);
  }
  displayOnlyScreen(screenId);
  setup.onShown(step);
}

const setup = createSetupController({
  companion,
  onShowScreen: (screenId) => {
    const step = setupStepForScreen(screenId);
    if (step) showSetupStep(step);
  },
  onDone: () => {
    setupActive = false;
    if (tabs) tabs.hidden = false;
    window.location.hash = "#now";
    showScreen();
  },
});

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
  if (!setupActive) {
    showNormalScreen(requested);
    return;
  }
  if (tabs) tabs.hidden = true;
  const resolved = setup.resolveScreen(requested);
  showSetupStep(resolved.step);
}

searchField.addEventListener("input", () => picker.input(searchField.value));
window.addEventListener("hashchange", showScreen);
if (tabs) tabs.hidden = true;

async function startSetup() {
  try {
    const result = await setup.load();
    if (!result.done) {
      setupActive = true;
      setup.begin();
      if (tabs) tabs.hidden = true;
      showSetupStep(result.step);
      return;
    }
  } catch {
    // The ordinary companion screen still opens when setup cannot be loaded.
  }
  setupActive = false;
  if (tabs) tabs.hidden = false;
  showScreen();
}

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

void startSetup();
openContentStream({
  createSource: () => new EventSource("/events/companion"),
  onView: (view) => {
    if (versionGuard.check(view)) return;
    nowScreen.renderNow(view);
  },
  schedule: (callback, delay) => window.setTimeout(callback, delay),
});
