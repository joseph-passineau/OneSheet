/* The Updates settings page: look for a new version and install it. */

import { readPageVersion } from "./connection.js";
import { clearError, ensureOk, showError } from "./elements.js";

export const INSTALLING_TEXT = "Installing\u2026 The display will restart.";
export const RESTARTING_TEXT = "Restarting\u2026";
export const UPDATES_LOAD_ERROR = "Could not load the update page. Try again.";
export const UPDATES_CHECK_ERROR = "Could not check for a new version. Try again.";
export const UPDATES_INSTALL_ERROR = "Could not start the update. Try again.";
export const UPDATES_POLL_MS = 1000;
export const EMPTY_POLL_LIMIT = 60;

function makeScreen(options) {
  const { companion } = options;
  return {
    fetchImpl: options.fetchImpl ?? ((url, init) => fetch(url, init)),
    schedule: options.schedule ?? ((callback, delay) => window.setTimeout(callback, delay)),
    cancel: options.cancel ?? ((id) => window.clearTimeout(id)),
    reload: options.reload ?? (() => window.location.reload()),
    pageVersion: options.pageVersion ?? readPageVersion(),
    errorElement: options.errorElement,
    checkButton: companion.querySelector(".updates-check"),
    availableElement: companion.querySelector(".updates-available"),
    heading: companion.querySelector(".updates-available-heading"),
    notes: companion.querySelector(".updates-available-notes"),
    installButton: companion.querySelector(".updates-install"),
    progress: companion.querySelector(".updates-progress"),
    resultElement: companion.querySelector(".updates-result"),
    available: null,
    checking: false,
    installing: false,
    pollTimer: null,
    pollActive: false,
    emptyPolls: 0,
  };
}

function setProgress(screen, text) {
  screen.progress.textContent = text;
  screen.progress.hidden = !text;
}

function hideProgress(screen) {
  setProgress(screen, "");
}

function setResult(screen, text) {
  screen.resultElement.textContent = text ?? "";
  screen.resultElement.hidden = !text;
}

function showAvailable(screen, update) {
  screen.available = update;
  screen.heading.textContent = `Version ${update.version} is available`;
  screen.notes.textContent = update.notes;
  screen.installButton.textContent = `Install version ${update.version}`;
  screen.availableElement.hidden = false;
}

function hideAvailable(screen) {
  screen.available = null;
  screen.availableElement.hidden = true;
  screen.heading.textContent = "";
  screen.notes.textContent = "";
  screen.installButton.textContent = "";
}

function updateButtons(screen) {
  const disabled = screen.checking || screen.installing;
  screen.checkButton.disabled = disabled;
  screen.installButton.disabled = disabled;
}

function stopPolling(screen) {
  screen.pollActive = false;
  if (screen.pollTimer !== null) {
    screen.cancel(screen.pollTimer);
    screen.pollTimer = null;
  }
}

function scheduleNextPoll(screen) {
  screen.pollTimer = screen.schedule(() => {
    if (!screen.pollActive) return;
    void pollOnce(screen);
  }, UPDATES_POLL_MS);
}

function startPolling(screen) {
  screen.pollActive = true;
  screen.emptyPolls = 0;
  if (screen.pollTimer === null) scheduleNextPoll(screen);
}

function applyUninstalled(screen) {
  screen.checkButton.hidden = true;
  hideAvailable(screen);
  hideProgress(screen);
  setResult(screen, null);
  screen.installing = false;
  stopPolling(screen);
  updateButtons(screen);
}

function applyInstalling(screen) {
  screen.installing = true;
  clearError(screen.errorElement);
  hideAvailable(screen);
  setResult(screen, null);
  setProgress(screen, INSTALLING_TEXT);
  updateButtons(screen);
  startPolling(screen);
}

function applyState(screen, state) {
  if (!state.installed) {
    applyUninstalled(screen);
    return;
  }
  screen.checkButton.hidden = false;
  if (state.busy) {
    applyInstalling(screen);
    return;
  }
  screen.installing = false;
  updateButtons(screen);
  hideProgress(screen);
  setResult(screen, state.result ?? "");
}

function finishResult(screen, text) {
  stopPolling(screen);
  screen.installing = false;
  screen.emptyPolls = 0;
  hideProgress(screen);
  setResult(screen, text);
  updateButtons(screen);
}

function handleEmptyPoll(screen) {
  screen.emptyPolls += 1;
  if (screen.emptyPolls >= EMPTY_POLL_LIMIT) {
    stopPolling(screen);
    screen.installing = false;
    hideProgress(screen);
    updateButtons(screen);
    showError(screen.errorElement, new Error(UPDATES_INSTALL_ERROR), UPDATES_INSTALL_ERROR);
    return;
  }
  scheduleNextPoll(screen);
}

function handlePollState(screen, state) {
  if (!state.installed) {
    stopPolling(screen);
    return;
  }
  if (state.version && screen.pageVersion && state.version !== screen.pageVersion) {
    stopPolling(screen);
    screen.reload();
    return;
  }
  if (state.busy) {
    screen.emptyPolls = 0;
    clearError(screen.errorElement);
    setProgress(screen, INSTALLING_TEXT);
    scheduleNextPoll(screen);
    return;
  }
  if (state.result) {
    finishResult(screen, state.result);
    return;
  }
  handleEmptyPoll(screen);
}

function connectionLost(screen) {
  clearError(screen.errorElement);
  setProgress(screen, RESTARTING_TEXT);
  scheduleNextPoll(screen);
}

async function pollOnce(screen) {
  screen.pollTimer = null;
  if (!screen.pollActive) return;
  try {
    const response = await screen.fetchImpl("/api/updates");
    await ensureOk(response, UPDATES_CHECK_ERROR);
    handlePollState(screen, await response.json());
  } catch {
    connectionLost(screen);
  }
}

async function look(screen) {
  if (screen.checking || screen.installing) return;
  screen.checking = true;
  clearError(screen.errorElement);
  hideAvailable(screen);
  setResult(screen, null);
  hideProgress(screen);
  updateButtons(screen);
  try {
    const response = await screen.fetchImpl("/api/updates/check", { method: "POST" });
    await ensureOk(response, UPDATES_CHECK_ERROR);
    const body = await response.json();
    if (body.available) showAvailable(screen, body.available);
    else if (body.result) setResult(screen, body.result);
  } catch (error) {
    showError(screen.errorElement, error, UPDATES_CHECK_ERROR);
  } finally {
    screen.checking = false;
    updateButtons(screen);
  }
}

async function install(screen) {
  if (screen.checking || screen.installing || screen.available === null) return;
  screen.installing = true;
  clearError(screen.errorElement);
  hideAvailable(screen);
  setResult(screen, null);
  hideProgress(screen);
  updateButtons(screen);
  try {
    const response = await screen.fetchImpl("/api/updates/install", {
      method: "POST",
    });
    await ensureOk(response, UPDATES_INSTALL_ERROR);
  } catch (error) {
    screen.installing = false;
    updateButtons(screen);
    showError(screen.errorElement, error, UPDATES_INSTALL_ERROR);
    return;
  }
  setProgress(screen, INSTALLING_TEXT);
  startPolling(screen);
}

async function load(screen) {
  clearError(screen.errorElement);
  try {
    const response = await screen.fetchImpl("/api/updates");
    await ensureOk(response, UPDATES_LOAD_ERROR);
    applyState(screen, await response.json());
  } catch (error) {
    if (screen.installing) {
      setProgress(screen, RESTARTING_TEXT);
      return;
    }
    showError(screen.errorElement, error, UPDATES_LOAD_ERROR);
  }
}

export function createUpdatesScreen(options) {
  const screen = makeScreen(options);
  screen.checkButton?.addEventListener("click", () => void look(screen));
  screen.installButton?.addEventListener("click", () => void install(screen));
  return { load: () => load(screen), stop: () => stopPolling(screen) };
}
