/* Shared state, labels and navigation for the first setup. */

import { responseReason } from "./elements.js";
import { SAVE_ERROR } from "./settings.js";
import {
  clearProgress,
  firstUnansweredStep,
  orderedSetupSteps,
  SETUP_POLL_MS,
  setCheckedValue,
  setupScreenId,
  setupStepForScreen,
  writeProgress,
} from "./setup_state.js";

export const KEY_BUTTON_TEXT = "Check the key and continue";
export const CHECKING_TEXT = "Checking…";
export const NO_PLAYERS_TEXT = "No player found yet. Turn on your TV or your Chromecast.";
export const KEY_SAVE_ERROR = "Could not save the key. Try again.";
export const PLAYERS_SAVE_ERROR = "Could not save the players. Try again.";
export const PLAYERS_LOAD_ERROR = "Could not load the players. Try again.";
export const PAIR_SCREEN_ID = "setup-pair";

export function defaultStorage() {
  try {
    return globalThis.window?.sessionStorage ?? null;
  } catch {
    return null;
  }
}

export function collectRefs(companion) {
  const query = (selector) => companion.querySelector(selector);
  return {
    tabs: query(".tabs"),
    keyInput: query(".setup-key"),
    keyButton: query(".setup-key-next"),
    keyError: query(".setup-key-error"),
    screenNext: query(".setup-screen-next"),
    screenError: query(".setup-screen-error"),
    languageButton: query(".setup-language-next"),
    languageError: query(".setup-language-error"),
    ratingButton: query(".setup-rating-next"),
    ratingError: query(".setup-rating-error"),
    playersButton: query(".setup-players-next"),
    playersError: query(".setup-players-error"),
  };
}

export function createState(options) {
  return {
    active: false,
    data: null,
    completed: [],
    currentStep: "screen",
    screenSave: null,
    busy: false,
    pollTimer: null,
    pairing: false,
    returnStep: null,
    bound: false,
    options: {
      onShowScreen: options.onShowScreen,
      onDone: options.onDone,
      schedule: options.schedule ?? ((callback, delay) => window.setTimeout(callback, delay)),
      cancel: options.cancel ?? ((id) => window.clearTimeout(id)),
    },
  };
}

export function populate(companion, data) {
  setCheckedValue(companion, ".setup-rotation", data.rotation);
  setCheckedValue(companion, ".setup-language", data.language);
  setCheckedValue(companion, ".setup-rating", data.rating_limit);
}

function labelForStep(step, steps) {
  const index = steps.indexOf(step);
  return index >= 0 ? `Step ${index + 1} of ${steps.length}` : null;
}

function backForStep(step, steps) {
  const index = steps.indexOf(step);
  return index > 0 ? `#${setupScreenId(steps[index - 1])}` : null;
}

function updateSection(section, steps) {
  const step = setupStepForScreen(section.dataset.screen);
  if (!step) return;
  const label = section.querySelector(".setup-step");
  const text = labelForStep(step, steps);
  if (label && text !== null) label.textContent = text;
  const back = section.querySelector(".setup-back");
  const href = backForStep(step, steps);
  if (back && href !== null) back.href = href;
}

export function updateStepLabels(ctx) {
  const steps = ctx.controller.orderedSteps();
  for (const section of ctx.companion.querySelectorAll("[data-screen]")) {
    updateSection(section, steps);
  }
}

export function completeStep(ctx, step) {
  const completed = ctx.controller.completed;
  if (completed.includes(step)) return;
  completed.push(step);
  writeProgress(ctx.storage, completed);
}

export function goToStep(ctx, step) {
  ctx.controller.currentStep = step;
  if (ctx.controller.options.onShowScreen) {
    ctx.controller.options.onShowScreen(setupScreenId(step));
  }
}

export function goNextStep(ctx, step) {
  const steps = ctx.controller.orderedSteps();
  const next = steps[steps.indexOf(step) + 1];
  if (next) goToStep(ctx, next);
}

function stopPoll(ctx) {
  if (ctx.controller.pollTimer === null) return;
  ctx.controller.options.cancel(ctx.controller.pollTimer);
  ctx.controller.pollTimer = null;
}

export function stopTimers(ctx) {
  ctx.players.stop();
  stopPoll(ctx);
}

export function finishSetup(ctx) {
  const controller = ctx.controller;
  controller.active = false;
  controller.pairing = false;
  controller.returnStep = null;
  stopTimers(ctx);
  clearProgress(ctx.storage);
  if (controller.options.onDone) controller.options.onDone();
}

export function stopSetup(ctx) {
  const controller = ctx.controller;
  controller.active = false;
  controller.pairing = false;
  controller.returnStep = null;
  stopTimers(ctx);
  clearProgress(ctx.storage);
}

export function requirePairing(ctx) {
  const controller = ctx.controller;
  if (!controller.pairing) {
    controller.returnStep = controller.currentStep;
  }
  controller.pairing = true;
  controller.active = true;
  ctx.players.stop();
  if (controller.options.onShowScreen) {
    controller.options.onShowScreen(PAIR_SCREEN_ID);
  }
}

async function readDone() {
  const response = await fetch("/api/setup");
  if (response.status === 401) {
    const reason = await responseReason(response);
    if (reason === "pin") return { done: true };
    if (reason === "pairing") return { done: false, pairing: true };
    return { done: false };
  }
  if (!response.ok) throw new Error(SAVE_ERROR);
  return response.json();
}

async function checkSetupStillOpen(ctx) {
  try {
    const data = await readDone();
    if (data.done) finishSetup(ctx);
    else if (data.pairing && !ctx.controller.pairing) requirePairing(ctx);
  } catch {
    // Try again on the next poll.
  }
}

export function schedulePoll(ctx) {
  const controller = ctx.controller;
  if (!controller.active) return;
  if (controller.pollTimer !== null) {
    controller.options.cancel(controller.pollTimer);
    controller.pollTimer = null;
  }
  controller.pollTimer = controller.options.schedule(async () => {
    controller.pollTimer = null;
    if (!controller.active) return;
    await checkSetupStillOpen(ctx);
    schedulePoll(ctx);
  }, SETUP_POLL_MS);
}

export function resolveScreen(controller, requestedId) {
  const steps = controller.orderedSteps();
  const step = setupStepForScreen(requestedId);
  if (step && steps.includes(step)) return { step, screenId: setupScreenId(step) };
  const fallback = firstUnansweredStep(steps, controller.completed);
  return { step: fallback, screenId: setupScreenId(fallback) };
}

export function initialStepFor(controller) {
  return firstUnansweredStep(controller.orderedSteps(), controller.completed);
}

export function orderedFor(controller) {
  return orderedSetupSteps(Boolean(controller.data?.key_from_environment));
}
