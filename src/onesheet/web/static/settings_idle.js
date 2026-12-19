/* The "When nothing is playing" settings screen. */

import { responseError, sentence } from "./elements.js";
import { createChangeController, LOAD_ERROR, requestSettings, SAVE_ERROR } from "./settings.js";

const IDLE_CHANGE_SELECTOR = ".idle-kind, .idle-rating, .idle-time";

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
      errorElement.textContent = sentence(error, LOAD_ERROR);
      errorElement.hidden = false;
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
