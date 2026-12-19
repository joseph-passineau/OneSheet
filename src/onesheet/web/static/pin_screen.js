/* The PIN screen shown when the settings are protected. */

import { responseError, sentence } from "./elements.js";

export const PIN_OPEN_ERROR = "Wrong PIN.";

function makePanel(options) {
  const companion = options.companion;
  return {
    companion,
    onRequest: options.onRequest,
    onOpened: options.onOpened,
    input: companion.querySelector(".pin-input"),
    button: companion.querySelector(".pin-open"),
    error: companion.querySelector(".pin-error"),
    requestedHash: "#settings",
    busy: false,
  };
}

function clearError(panel) {
  if (!panel.error) return;
  panel.error.textContent = "";
  panel.error.hidden = true;
}

function showError(panel, message) {
  if (!panel.error) return;
  panel.error.textContent = message;
  panel.error.hidden = false;
}

function clearInput(panel) {
  if (panel.input) panel.input.value = "";
}

async function attemptOpen(pin) {
  const response = await fetch("/api/pin/open", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pin }),
  });
  if (response.ok) return { ok: true, message: null };
  return { ok: false, message: await responseError(response, PIN_OPEN_ERROR) };
}

async function openPin(panel) {
  if (panel.busy) return;
  panel.busy = true;
  if (panel.button) panel.button.disabled = true;
  clearError(panel);
  try {
    const result = await attemptOpen(panel.input ? panel.input.value : "");
    if (!result.ok) {
      clearInput(panel);
      showError(panel, result.message);
      return;
    }
    clearInput(panel);
    clearError(panel);
    if (panel.onOpened) panel.onOpened(panel.requestedHash);
  } catch (failure) {
    clearInput(panel);
    showError(panel, sentence(failure, PIN_OPEN_ERROR));
  } finally {
    panel.busy = false;
    if (panel.button) panel.button.disabled = false;
  }
}

function requestPage(panel, hash) {
  panel.requestedHash = hash || "#settings";
  clearInput(panel);
  clearError(panel);
  if (panel.onRequest) panel.onRequest();
}

function bind(panel) {
  if (panel.button) panel.button.addEventListener("click", () => void openPin(panel));
  panel.input?.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    void openPin(panel);
  });
}

export function createPinScreen(options) {
  const panel = makePanel(options);
  bind(panel);
  return {
    requestPage: (hash) => requestPage(panel, hash),
    open: () => openPin(panel),
  };
}
