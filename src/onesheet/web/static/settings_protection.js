/* The "Burn-in protection" settings screen. */

import { sentence } from "./elements.js";
import {
  createChangeController,
  LOAD_ERROR,
  putSettings,
  requestSettings,
  SAVE_ERROR,
} from "./settings.js";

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

function showError(errorElement, text) {
  errorElement.textContent = text;
  errorElement.hidden = false;
}

async function loadProtection(companion, errorElement, setController) {
  errorElement.hidden = true;
  setController(null);
  try {
    const body = await requestSettings();
    const values = body.values.protection;
    writeProtectionSettings(companion, values);
    setController(
      createChangeController({
        initial: values,
        save: (next) => putSettings("protection", next),
        apply: (next) => writeProtectionSettings(companion, next),
        onError: (error) => showError(errorElement, sentence(error, SAVE_ERROR)),
      }),
    );
  } catch (error) {
    showError(errorElement, sentence(error, LOAD_ERROR));
  }
}

export function createProtectionSettingsScreen({ companion, errorElement }) {
  let controller = null;

  function handleChange(event) {
    if (controller === null || !event.target.matches?.(PROTECTION_CHANGE_SELECTOR)) return;
    const next = readProtectionSettings(companion);
    const refusal = refusedTime(next);
    if (refusal !== null) {
      writeProtectionSettings(companion, controller.values);
      showError(errorElement, refusal);
      return;
    }
    errorElement.hidden = true;
    controller.change(next);
  }

  companion.addEventListener("change", handleChange);
  return {
    load: () =>
      loadProtection(companion, errorElement, (next) => {
        controller = next;
      }),
  };
}
