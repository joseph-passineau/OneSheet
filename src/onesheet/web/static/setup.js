/* The first setup steps on the companion. */

import { clearError, responseError, showError } from "./elements.js";
import { putSettings, SAVE_ERROR } from "./settings.js";
import { bindActions } from "./setup_actions.js";
import {
  collectRefs,
  completeStep,
  createState,
  defaultStorage,
  goNextStep,
  initialStepFor,
  orderedFor,
  PLAYERS_LOAD_ERROR,
  populate,
  resolveScreen,
  schedulePoll,
  updateStepLabels,
} from "./setup_context.js";
import { createPlayersPanel } from "./setup_players.js";
import { checkedValue, clearProgress, readProgress, setCheckedValue } from "./setup_state.js";

async function requestJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(await responseError(response, SAVE_ERROR));
  return response.json();
}

async function loadSetup(ctx) {
  const data = await requestJson("/api/setup");
  const controller = ctx.controller;
  controller.data = data;
  controller.completed = readProgress(ctx.storage);
  populate(ctx.companion, data);
  updateStepLabels(ctx);
  if (data.done) {
    controller.active = false;
    clearProgress(ctx.storage);
    return { done: true };
  }
  if (data.key_from_environment) {
    controller.completed = controller.completed.filter((step) => step !== "key");
  }
  controller.active = true;
  return { done: false, step: controller.initialStep() };
}

function showStep(ctx, step) {
  ctx.controller.currentStep = step;
  updateStepLabels(ctx);
  if (step === "players") ctx.players.start();
  else ctx.players.stop();
}

function saveRotation(ctx, rotation) {
  clearError(ctx.refs.screenError);
  return putSettings("screen", { rotation }).catch((error) => {
    showError(ctx.refs.screenError, error, SAVE_ERROR);
  });
}

function onRotationChange(ctx, input) {
  if (!input.checked) return;
  ctx.controller.screenSave = saveRotation(ctx, input.value);
}

function bindRotation(ctx) {
  for (const input of ctx.companion.querySelectorAll(".setup-rotation")) {
    input.addEventListener("change", () => onRotationChange(ctx, input));
  }
}

async function onScreenNext(ctx) {
  if (ctx.refs.screenError && !ctx.refs.screenError.hidden) {
    const rotation = checkedValue(ctx.companion, ".setup-rotation");
    if (rotation !== null) ctx.controller.screenSave = saveRotation(ctx, rotation);
  }
  if (ctx.controller.screenSave) await ctx.controller.screenSave;
  if (ctx.refs.screenError && !ctx.refs.screenError.hidden) return;
  completeStep(ctx, "screen");
  goNextStep(ctx, "screen");
}

function beginSetup(ctx) {
  ctx.controller.active = true;
  if (ctx.refs.tabs) ctx.refs.tabs.hidden = true;
  bindRotation(ctx);
  bindActions(ctx);
  ctx.refs.screenNext?.addEventListener("click", () => void onScreenNext(ctx));
  schedulePoll(ctx);
}

function wireController(ctx) {
  const controller = ctx.controller;
  controller.orderedSteps = () => orderedFor(controller);
  controller.resolveScreen = (requestedId) => resolveScreen(controller, requestedId);
  controller.initialStep = () => initialStepFor(controller);
  controller.onShown = (step) => showStep(ctx, step);
  controller.refreshPlayers = () => ctx.players.refresh();
  controller.load = () => loadSetup(ctx);
  controller.begin = () => beginSetup(ctx);
}

export function createSetupController(options) {
  const controller = createState(options);
  const refs = collectRefs(options.companion);
  const players = createPlayersPanel({
    companion: options.companion,
    schedule: controller.options.schedule,
    cancel: controller.options.cancel,
    requestPlayers: () => requestJson("/api/players"),
    onError: (error) => showError(refs.playersError, error, PLAYERS_LOAD_ERROR),
    onClearError: () => clearError(refs.playersError),
  });
  const ctx = {
    companion: options.companion,
    controller,
    players,
    refs,
    storage: options.storage ?? defaultStorage(),
  };
  setCheckedValue(options.companion, ".setup-rotation", "none");
  wireController(ctx);
  return controller;
}
