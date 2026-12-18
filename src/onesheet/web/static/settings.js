/* The settings menu and the "When nothing is playing" screen. */

import { responseError, sentence } from "./elements.js";

export const SAVE_ERROR = "Could not save the setting. Try again.";
export const LOAD_ERROR = "Could not load the settings. Try again.";
const IDLE_CHANGE_SELECTOR = ".idle-kind, .idle-rating, .idle-time";

async function requestSettings() {
  const response = await fetch("/api/settings");
  if (!response.ok) throw new Error(await responseError(response, LOAD_ERROR));
  return response.json();
}

async function saveIdleSettings(values) {
  const response = await fetch("/api/settings/idle", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(values),
  });
  if (!response.ok) throw new Error(await responseError(response, SAVE_ERROR));
  return response;
}

export function readIdleSettings(root) {
  const kinds = [...root.querySelectorAll(".idle-kind")]
    .filter((input) => input.checked)
    .map((input) => input.value);
  return {
    kinds,
    rating_limit: root.querySelector(".idle-rating").value,
    time_per_poster_seconds: Number(root.querySelector(".idle-time").value),
  };
}

export function writeIdleSettings(root, values) {
  for (const input of root.querySelectorAll(".idle-kind")) {
    input.checked = values.kinds.includes(input.value);
  }
  root.querySelector(".idle-rating").value = values.rating_limit;
  root.querySelector(".idle-time").value = String(values.time_per_poster_seconds);
}

export function createChangeController({ initial, save, apply, onError }) {
  let latest = initial;
  let generation = 0;

  async function change(next) {
    const before = latest;
    latest = next;
    generation += 1;
    const current = generation;
    apply(next);
    try {
      await save(next);
    } catch (error) {
      if (current !== generation) return;
      latest = before;
      apply(before);
      onError(error);
    }
  }

  return {
    change,
    get values() {
      return latest;
    },
  };
}

function showError(errorElement, error) {
  errorElement.textContent = sentence(error, LOAD_ERROR);
  errorElement.hidden = false;
}

export function createSettingsMenu({ companion, errorElement }) {
  async function load() {
    errorElement.hidden = true;
    try {
      const body = await requestSettings();
      for (const line of companion.querySelectorAll("[data-page-line]")) {
        const page = body.pages.find((item) => item.page === line.dataset.pageLine);
        line.textContent = page ? page.line : "";
      }
    } catch (error) {
      showError(errorElement, error);
    }
  }

  return { load };
}

export function createIdleSettingsScreen({ companion, errorElement }) {
  let controller = null;

  function showSaveError(error) {
    errorElement.textContent = sentence(error, SAVE_ERROR);
    errorElement.hidden = false;
  }

  async function load() {
    errorElement.hidden = true;
    controller = null;
    try {
      const body = await requestSettings();
      const values = body.values.idle;
      writeIdleSettings(companion, values);
      controller = createChangeController({
        initial: values,
        save: saveIdleSettings,
        apply: (next) => writeIdleSettings(companion, next),
        onError: showSaveError,
      });
    } catch (error) {
      showError(errorElement, error);
    }
  }

  function handleChange(event) {
    if (controller === null || !event.target.matches?.(IDLE_CHANGE_SELECTOR)) return;
    errorElement.hidden = true;
    controller.change(readIdleSettings(companion));
  }

  companion.addEventListener("change", handleChange);
  return { load };
}
