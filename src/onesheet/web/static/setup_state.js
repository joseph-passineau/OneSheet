/* Values, step order and saved progress for the first setup. */

export const SETUP_SCREEN_IDS = {
  screen: "setup-screen",
  key: "setup-key",
  language: "setup-language",
  rating: "setup-rating",
  players: "setup-players",
};
export const SETUP_STEPS = ["screen", "key", "language", "rating", "players"];
export const STEP_SCREENS = Object.fromEntries(
  Object.entries(SETUP_SCREEN_IDS).map(([step, screen]) => [screen, step]),
);
export const PROGRESS_KEY = "onesheet-setup-progress";
export const PLAYERS_REFRESH_MS = 3000;
export const SETUP_POLL_MS = 3000;

export function orderedSetupSteps(keyFromEnvironment) {
  return keyFromEnvironment ? SETUP_STEPS.filter((step) => step !== "key") : [...SETUP_STEPS];
}

export function setupScreenId(step) {
  return SETUP_SCREEN_IDS[step];
}

export function setupStepForScreen(screenId) {
  return STEP_SCREENS[screenId] ?? null;
}

export function firstUnansweredStep(ordered, completed) {
  return ordered.find((step) => !completed.includes(step)) ?? ordered[ordered.length - 1];
}

export function readProgress(storage) {
  try {
    const raw = storage?.getItem(PROGRESS_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((item) => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function writeProgress(storage, completed) {
  try {
    storage?.setItem(PROGRESS_KEY, JSON.stringify(completed));
  } catch {
    // Storage may be unavailable; setup still works in this tab.
  }
}

export function clearProgress(storage) {
  try {
    storage?.removeItem(PROGRESS_KEY);
  } catch {
    // Storage may be unavailable.
  }
}

export function checkedValue(root, selector) {
  const inputs = [...root.querySelectorAll(selector)];
  return inputs.find((input) => input.checked)?.value ?? null;
}

export function setCheckedValue(root, selector, value) {
  for (const input of root.querySelectorAll(selector)) {
    input.checked = input.value === value;
  }
}
