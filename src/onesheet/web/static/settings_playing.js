/* The "When something is playing" settings screen. */

import { sentence } from "./elements.js";
import {
  createChangeController,
  LOAD_ERROR,
  putSettings,
  requestSettings,
  SAVE_ERROR,
} from "./settings.js";

const PLAYING_CHANGE_SELECTOR = ".playing-other, .playing-minutes";

export function readPlayingSettings(root) {
  return {
    other_posters: root.querySelector(".playing-other").checked,
    minutes_per_poster: Number(root.querySelector(".playing-minutes").value),
  };
}

export function writePlayingSettings(root, values) {
  root.querySelector(".playing-other").checked = values.other_posters;
  root.querySelector(".playing-minutes").value = String(values.minutes_per_poster);
}

export function createPlayingSettingsScreen({ companion, errorElement }) {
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
      const values = body.values.playing;
      writePlayingSettings(companion, values);
      controller = createChangeController({
        initial: values,
        save: (next) => putSettings("playing", next),
        apply: (next) => writePlayingSettings(companion, next),
        onError: showSaveError,
      });
    } catch (error) {
      errorElement.textContent = sentence(error, LOAD_ERROR);
      errorElement.hidden = false;
    }
  }

  function handleChange(event) {
    if (controller === null || !event.target.matches?.(PLAYING_CHANGE_SELECTOR)) return;
    errorElement.hidden = true;
    controller.change(readPlayingSettings(companion));
  }

  companion.addEventListener("change", handleChange);
  return { load };
}
