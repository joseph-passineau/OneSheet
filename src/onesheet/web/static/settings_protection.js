/* The "Burn-in protection" settings screen. */

import { createSettingsPage } from "./settings.js";

const PROTECTION_CHANGE_SELECTOR = [
  ".protection-shift",
  ".protection-dim",
  ".protection-dark",
  ".protection-night",
  ".protection-from",
  ".protection-to",
].join(", ");
export const MISSING_TIME_ERROR = "Enter both night hours as a time.";
export const SAME_TIME_ERROR = "The night hours must start and end at different times.";

function minuteText(value) {
  return value ? String(value).slice(0, 5) : "";
}

export function readProtectionSettings(root) {
  const dark = root.querySelector(".protection-dark").value;
  return {
    shift: root.querySelector(".protection-shift").checked,
    dim: root.querySelector(".protection-dim").value,
    dark_after_minutes: dark === "" ? null : Number(dark),
    night: root.querySelector(".protection-night").checked,
    night_from: root.querySelector(".protection-from").value,
    night_to: root.querySelector(".protection-to").value,
  };
}

export function writeProtectionSettings(root, values) {
  root.querySelector(".protection-shift").checked = values.shift;
  root.querySelector(".protection-dim").value = values.dim;
  const dark = values.dark_after_minutes;
  root.querySelector(".protection-dark").value =
    dark === null || dark === undefined ? "" : String(dark);
  root.querySelector(".protection-night").checked = values.night;
  root.querySelector(".protection-from").value = values.night_from;
  root.querySelector(".protection-to").value = values.night_to;
  root.querySelector(".hours").hidden = !values.night;
}

function refusedTime(values) {
  if (!minuteText(values.night_from) || !minuteText(values.night_to)) {
    return MISSING_TIME_ERROR;
  }
  if (minuteText(values.night_from) === minuteText(values.night_to)) {
    return SAME_TIME_ERROR;
  }
  return null;
}

export function createProtectionSettingsScreen({ companion, errorElement }) {
  return createSettingsPage({
    companion,
    errorElement,
    page: "protection",
    selector: PROTECTION_CHANGE_SELECTOR,
    read: readProtectionSettings,
    write: writeProtectionSettings,
    refuse: refusedTime,
  });
}
