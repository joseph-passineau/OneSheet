/* The "When nothing is playing" settings screen. */

import { createSettingsPage } from "./settings.js";

const IDLE_CHANGE_SELECTOR = ".idle-kind, .idle-rating, .idle-time";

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
  return createSettingsPage({
    companion,
    errorElement,
    page: "idle",
    selector: IDLE_CHANGE_SELECTOR,
    read: readIdleSettings,
    write: writeIdleSettings,
  });
}
