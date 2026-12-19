/* The "When something is playing" settings screen. */

import { createSettingsPage } from "./settings.js";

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
  return createSettingsPage({
    companion,
    errorElement,
    page: "playing",
    selector: PLAYING_CHANGE_SELECTOR,
    read: readPlayingSettings,
    write: writePlayingSettings,
  });
}
