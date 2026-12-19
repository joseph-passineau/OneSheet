/* Saves for the first setup steps. */

import { responseError } from "./elements.js";
import { putSettings, requestSettings, SAVE_ERROR } from "./settings.js";
import {
  CHECKING_TEXT,
  clearError,
  completeStep,
  finishSetup,
  goNextStep,
  KEY_SAVE_ERROR,
  PLAYERS_SAVE_ERROR,
  showError,
} from "./setup_context.js";
import { checkedValue } from "./setup_state.js";

async function putKey(key) {
  const response = await fetch("/api/key", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  });
  if (!response.ok) throw new Error(await responseError(response, KEY_SAVE_ERROR));
  return response;
}

async function postDone() {
  const response = await fetch("/api/setup/done", { method: "POST" });
  if (!response.ok) {
    throw new Error(await responseError(response, "Could not finish setup. Try again."));
  }
  return response;
}

export async function runAction(controller, button, errorElement, fallback, action, busyText) {
  if (controller.busy) return;
  controller.busy = true;
  clearError(errorElement);
  const original = button?.textContent;
  setButton(button, true, busyText);
  try {
    await action();
  } catch (error) {
    showError(errorElement, error, fallback);
  } finally {
    controller.busy = false;
    setButton(button, false, original);
  }
}

function setButton(button, busy, text) {
  if (!button) return;
  button.disabled = busy;
  if (text !== null && text !== undefined) button.textContent = text;
}

async function checkKey(ctx) {
  const value = ctx.refs.keyInput ? ctx.refs.keyInput.value : "";
  if (!value.trim() && ctx.controller.data?.has_key) {
    completeStep(ctx, "key");
    goNextStep(ctx, "key");
    return;
  }
  await runAction(
    ctx.controller,
    ctx.refs.keyButton,
    ctx.refs.keyError,
    KEY_SAVE_ERROR,
    async () => {
      await putKey(value);
      if (ctx.refs.keyInput) ctx.refs.keyInput.value = "";
      if (ctx.controller.data) ctx.controller.data.has_key = true;
      completeStep(ctx, "key");
      goNextStep(ctx, "key");
    },
    CHECKING_TEXT,
  );
}

async function saveLanguage(ctx) {
  const value = checkedValue(ctx.companion, ".setup-language");
  if (value === null) return;
  await runAction(
    ctx.controller,
    ctx.refs.languageButton,
    ctx.refs.languageError,
    SAVE_ERROR,
    async () => {
      await putSettings("language", { posters: value });
      if (ctx.controller.data) ctx.controller.data.language = value;
      completeStep(ctx, "language");
      goNextStep(ctx, "language");
    },
  );
}

async function saveRating(ctx) {
  const value = checkedValue(ctx.companion, ".setup-rating");
  if (value === null) return;
  await runAction(
    ctx.controller,
    ctx.refs.ratingButton,
    ctx.refs.ratingError,
    SAVE_ERROR,
    async () => {
      const settings = await requestSettings();
      await putSettings("idle", { ...settings.values.idle, rating_limit: value });
      if (ctx.controller.data) ctx.controller.data.rating_limit = value;
      completeStep(ctx, "rating");
      goNextStep(ctx, "rating");
    },
  );
}

async function savePlayersAndFinish(ctx) {
  await runAction(
    ctx.controller,
    ctx.refs.playersButton,
    ctx.refs.playersError,
    PLAYERS_SAVE_ERROR,
    async () => {
      if (ctx.players.hasPlayers()) {
        await putSettings("players", { followed: ctx.players.selectedIds() });
      }
      await postDone();
      completeStep(ctx, "players");
      finishSetup(ctx);
    },
  );
}

export function bindActions(ctx) {
  ctx.refs.keyButton?.addEventListener("click", () => void checkKey(ctx));
  ctx.refs.languageButton?.addEventListener("click", () => void saveLanguage(ctx));
  ctx.refs.ratingButton?.addEventListener("click", () => void saveRating(ctx));
  ctx.refs.playersButton?.addEventListener("click", () => void savePlayersAndFinish(ctx));
}
