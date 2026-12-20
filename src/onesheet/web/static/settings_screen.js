/* The "Screen" settings page. */

import { createSettingsPage } from "./settings.js";

const SCREEN_CHANGE_SELECTOR = ".screen-rotation";

export function readScreenSettings(root) {
  const checked = [...root.querySelectorAll(".screen-rotation")].find((input) => input.checked);
  return { rotation: checked ? checked.value : "none" };
}

export function writeScreenSettings(root, values) {
  for (const input of root.querySelectorAll(".screen-rotation")) {
    input.checked = input.value === values.rotation;
  }
}

export function createScreenSettingsScreen({ companion, errorElement }) {
  return createSettingsPage({
    companion,
    errorElement,
    page: "screen",
    selector: SCREEN_CHANGE_SELECTOR,
    read: readScreenSettings,
    write: writeScreenSettings,
  });
}
