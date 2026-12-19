/* The "Language, PIN and TMDB key" settings page. */

import { clearError, ensureOk, showError } from "./elements.js";
import { createChangeController, putSettings, requestSettings, SAVE_ERROR } from "./settings.js";

export const KEY_SAVE_ERROR = "Could not save the key. Try again.";
export const PIN_SAVE_ERROR = "Could not save the PIN. Try again.";
export const PIN_FORMAT_ERROR = "The PIN must have 4 to 6 digits.";
export const KEY_ENVIRONMENT_TEXT = "This key comes from the computer's environment.";
export const PIN_SAVED_TEXT = "PIN saved.";
export const KEY_SAVED_TEXT = "Key saved.";
const PIN_PATTERN = /^[0-9]{4,6}$/;

function showSaved(element, text) {
  if (!element) return;
  element.textContent = text;
  element.hidden = false;
}

function query(root, selector) {
  return root.querySelector(selector);
}

export function showPinFields(root, visible) {
  const field = query(root, ".access-pin-field");
  const button = query(root, ".access-pin-save");
  if (field) field.hidden = !visible;
  if (button) button.hidden = !visible;
}

export function applyKeyMode(root, access) {
  const environment = query(root, ".access-key-environment");
  const field = query(root, ".access-key-field");
  const button = query(root, ".access-key-save");
  const input = query(root, ".access-key");
  if (environment) {
    environment.textContent = KEY_ENVIRONMENT_TEXT;
    environment.hidden = !access.key_from_environment;
  }
  if (field) field.hidden = access.key_from_environment;
  if (button) button.hidden = access.key_from_environment;
  if (input) {
    input.value = "";
    input.placeholder = access.has_key ? "A key is saved" : "";
  }
}

function makePanel(companion, errorElement) {
  const find = (selector) => query(companion, selector);
  return {
    companion,
    errorElement,
    languageSelect: find(".access-language"),
    languageError: find(".access-language-error"),
    pinOn: find(".access-pin-on"),
    pinInput: find(".access-pin"),
    pinSave: find(".access-pin-save"),
    pinError: find(".access-pin-error"),
    pinSaved: find(".access-pin-saved"),
    keyInput: find(".access-key"),
    keySave: find(".access-key-save"),
    keyError: find(".access-key-error"),
    keySaved: find(".access-key-saved"),
    languageController: null,
    hasPin: false,
    access: { has_pin: false, has_key: false, key_from_environment: false },
  };
}

async function sendPin(pin) {
  const response = await fetch("/api/pin", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pin }),
  });
  await ensureOk(response, PIN_SAVE_ERROR);
  return response;
}

async function removePin(panel) {
  clearError(panel.pinError);
  clearError(panel.pinSaved);
  try {
    await sendPin(null);
    panel.hasPin = false;
    if (panel.pinInput) panel.pinInput.value = "";
  } catch (error) {
    panel.hasPin = true;
    if (panel.pinOn) panel.pinOn.checked = true;
    showPinFields(panel.companion, true);
    showError(panel.pinError, error, PIN_SAVE_ERROR);
  }
}

async function savePin(panel) {
  clearError(panel.pinError);
  clearError(panel.pinSaved);
  const value = panel.pinInput ? panel.pinInput.value : "";
  if (!PIN_PATTERN.test(value)) {
    showError(panel.pinError, new Error(PIN_FORMAT_ERROR), PIN_FORMAT_ERROR);
    return;
  }
  if (panel.pinSave) panel.pinSave.disabled = true;
  try {
    await sendPin(value);
    panel.hasPin = true;
    if (panel.pinInput) panel.pinInput.value = "";
    showSaved(panel.pinSaved, PIN_SAVED_TEXT);
  } catch (error) {
    showError(panel.pinError, error, PIN_SAVE_ERROR);
  } finally {
    if (panel.pinSave) panel.pinSave.disabled = false;
  }
}

async function saveKey(panel) {
  clearError(panel.keyError);
  clearError(panel.keySaved);
  const value = panel.keyInput ? panel.keyInput.value : "";
  if (panel.keySave) {
    panel.keySave.disabled = true;
    panel.keySave.textContent = "Checking…";
  }
  try {
    const response = await fetch("/api/key", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key: value }),
    });
    await ensureOk(response, KEY_SAVE_ERROR);
    panel.access = { ...panel.access, has_key: true };
    if (panel.keyInput) {
      panel.keyInput.value = "";
      panel.keyInput.placeholder = "A key is saved";
    }
    showSaved(panel.keySaved, KEY_SAVED_TEXT);
  } catch (error) {
    showError(panel.keyError, error, KEY_SAVE_ERROR);
  } finally {
    if (panel.keySave) {
      panel.keySave.disabled = false;
      panel.keySave.textContent = "Check and save the new key";
    }
  }
}

function clearErrors(panel) {
  const elements = [
    panel.errorElement,
    panel.languageError,
    panel.pinError,
    panel.keyError,
    panel.pinSaved,
    panel.keySaved,
  ];
  for (const element of elements) clearError(element);
}

function languageControllerFor(panel) {
  return createChangeController({
    initial: { posters: panel.languageSelect ? panel.languageSelect.value : "en-CA" },
    save: (next) => putSettings("language", next),
    apply: (next) => {
      if (panel.languageSelect) panel.languageSelect.value = next.posters;
    },
    onError: (error) => showError(panel.languageError, error, SAVE_ERROR),
  });
}

async function loadAccess(panel) {
  clearErrors(panel);
  try {
    const body = await requestSettings();
    const language = body.values.language;
    panel.access = body.values.access;
    if (panel.languageSelect) panel.languageSelect.value = language.posters;
    panel.languageController = languageControllerFor(panel);
    panel.hasPin = panel.access.has_pin;
    if (panel.pinOn) panel.pinOn.checked = panel.hasPin;
    showPinFields(panel.companion, panel.hasPin);
    applyKeyMode(panel.companion, panel.access);
  } catch (error) {
    showError(panel.errorElement, error, SAVE_ERROR);
  }
}

function handlePinToggle(panel) {
  clearError(panel.pinError);
  showPinFields(panel.companion, panel.pinOn.checked);
  if (!panel.pinOn.checked && panel.hasPin) void removePin(panel);
}

function handleChange(panel, event) {
  if (event.target === panel.languageSelect && panel.languageController) {
    clearError(panel.languageError);
    panel.languageController.change({ posters: panel.languageSelect.value });
    return;
  }
  if (event.target === panel.pinOn) handlePinToggle(panel);
}

function bind(panel) {
  panel.companion.addEventListener("change", (event) => handleChange(panel, event));
  panel.pinSave?.addEventListener("click", () => void savePin(panel));
  panel.keySave?.addEventListener("click", () => void saveKey(panel));
}

export function createAccessSettingsScreen({ companion, errorElement }) {
  const panel = makePanel(companion, errorElement);
  bind(panel);
  return { load: () => loadAccess(panel) };
}
