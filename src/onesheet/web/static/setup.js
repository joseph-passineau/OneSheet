/* The first setup steps on the companion. */

import {
  clearError,
  ensureOk,
  responseError,
  responseReason,
  showError,
  UnauthorizedError,
} from "./elements.js";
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
  requirePairing,
  resolveScreen,
  schedulePoll,
  stopSetup,
  updateStepLabels,
} from "./setup_context.js";
import { createPlayersPanel } from "./setup_players.js";
import { checkedValue, clearProgress, readProgress, setCheckedValue } from "./setup_state.js";

async function requestJson(url) {
  const response = await fetch(url);
  await ensureOk(response, SAVE_ERROR);
  return response.json();
}

async function loadSetup(ctx) {
  const controller = ctx.controller;
  const response = await fetch("/api/setup");
  if (response.status === 401) {
    const reason = await responseReason(response);
    if (reason === "pairing") {
      controller.active = true;
      controller.pairing = true;
      return { done: false, pairing: true };
    }
    if (reason === "pin") {
      controller.active = false;
      controller.pairing = false;
      clearProgress(ctx.storage);
      return { done: true };
    }
    throw new Error(SAVE_ERROR);
  }
  if (!response.ok) throw new Error(await responseError(response, SAVE_ERROR));
  const data = await response.json();
  controller.data = data;
  controller.pairing = false;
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

async function resumeAfterPairing(ctx) {
  const preferred = ctx.controller.returnStep;
  const result = await loadSetup(ctx);
  if (result.done || result.pairing) return result;
  ctx.controller.screenSave = null; // The page now shows the rotation the service has.
  const steps = ctx.controller.orderedSteps();
  const step = preferred !== null && steps.includes(preferred) ? preferred : result.step;
  ctx.controller.returnStep = null;
  return { done: false, step };
}

function showStep(ctx, step) {
  ctx.controller.currentStep = step;
  updateStepLabels(ctx);
  if (step === "players") ctx.players.start();
  else ctx.players.stop();
}

function saveRotation(ctx, rotation) {
  clearError(ctx.refs.screenError);
  return putSettings("screen", { rotation })
    .then(() => true)
    .catch((error) => {
      if (!(error instanceof UnauthorizedError)) {
        showError(ctx.refs.screenError, error, SAVE_ERROR);
      }
      return false;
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

function rotationFailed(ctx) {
  return Boolean(ctx.refs.screenError && !ctx.refs.screenError.hidden);
}

function retryRotation(ctx) {
  const rotation = checkedValue(ctx.companion, ".setup-rotation");
  if (rotation !== null) ctx.controller.screenSave = saveRotation(ctx, rotation);
}

async function savePendingRotation(ctx) {
  if (!ctx.controller.screenSave) return true;
  const saved = await ctx.controller.screenSave;
  ctx.controller.screenSave = null;
  return saved;
}

async function onScreenNext(ctx) {
  if (rotationFailed(ctx)) retryRotation(ctx);
  if (!(await savePendingRotation(ctx))) return;
  if (rotationFailed(ctx)) return;
  completeStep(ctx, "screen");
  goNextStep(ctx, "screen");
}

function beginSetup(ctx) {
  ctx.controller.active = true;
  if (ctx.refs.tabs) ctx.refs.tabs.hidden = true;
  if (!ctx.controller.bound) {
    ctx.controller.bound = true;
    bindRotation(ctx);
    bindActions(ctx);
    ctx.refs.screenNext?.addEventListener("click", () => void onScreenNext(ctx));
  }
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
  controller.resumeAfterPairing = () => resumeAfterPairing(ctx);
  controller.requirePairing = () => requirePairing(ctx);
  controller.stop = () => stopSetup(ctx);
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
    onError: (error) => {
      if (!(error instanceof UnauthorizedError)) {
        showError(refs.playersError, error, PLAYERS_LOAD_ERROR);
      }
    },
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
