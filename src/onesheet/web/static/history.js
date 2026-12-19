/* The history page: list titles, remove one with undo, and clear all. */

import { createElement, posterNode, responseError, sentence } from "./elements.js";

export const HISTORY_LOAD_ERROR = "Could not load history. Try again.";
export const HISTORY_CHANGE_ERROR = "Could not change history. Try again.";

function lineKey(line) {
  return `${line.kind}:${line.tmdb_id}`;
}

async function requestHistory() {
  const response = await fetch("/api/history");
  if (!response.ok) throw new Error(await responseError(response, HISTORY_LOAD_ERROR));
  const body = await response.json();
  return body.lines;
}

async function sendHistoryChange(path, body) {
  const options = { method: "POST" };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    throw new Error(await responseError(response, HISTORY_CHANGE_ERROR));
  }
  return response;
}

function requestRemove(line) {
  return sendHistoryChange("/api/history/remove", {
    kind: line.kind,
    tmdb_id: line.tmdb_id,
  });
}

function requestRestore(line) {
  return sendHistoryChange("/api/history/restore", {
    kind: line.kind,
    tmdb_id: line.tmdb_id,
  });
}

function requestClear() {
  return sendHistoryChange("/api/history/clear");
}

function snapshot(state) {
  return { lines: [...state.lines], undo: state.undo };
}

async function loadHistoryAction(state, deps) {
  try {
    state.lines = await deps.load();
    state.undo = null;
    deps.onChange(snapshot(state));
    return true;
  } catch (error) {
    deps.onError(error);
    return false;
  }
}

async function removeLineAction(state, line, deps) {
  try {
    await deps.remove(line);
    const index = state.lines.findIndex((item) => lineKey(item) === lineKey(line));
    state.lines = state.lines.filter((item) => lineKey(item) !== lineKey(line));
    state.undo = { line, index: Math.max(0, index) };
    deps.onChange(snapshot(state));
    return true;
  } catch (error) {
    deps.onError(error);
    return false;
  }
}

async function undoRemovalAction(state, deps) {
  if (state.undo === null) return false;
  const removed = state.undo;
  try {
    await deps.restore(removed.line);
    const copy = [...state.lines];
    copy.splice(removed.index, 0, removed.line);
    state.lines = copy;
    state.undo = null;
    deps.onChange(snapshot(state));
    return true;
  } catch (error) {
    state.undo = null;
    deps.onChange(snapshot(state));
    deps.onError(error);
    return false;
  }
}

async function clearHistoryAction(state, deps) {
  try {
    await deps.clear();
    state.lines = [];
    state.undo = null;
    deps.onChange(snapshot(state));
    return true;
  } catch (error) {
    deps.onError(error);
    return false;
  }
}

export function createHistoryController(deps) {
  const state = { lines: [], undo: null };
  return {
    loadHistory: () => loadHistoryAction(state, deps),
    removeLine: (line) => removeLineAction(state, line, deps),
    undoRemoval: () => undoRemovalAction(state, deps),
    clearHistory: () => clearHistoryAction(state, deps),
  };
}

function historyLineElement(line, onRemove) {
  const item = createElement("li");
  item.append(posterNode(line.poster_url));
  const info = createElement("span");
  info.append(createElement("b", null, line.name));
  info.append(document.createTextNode(line.meta));
  info.append(document.createElement("br"));
  info.append(document.createTextNode(line.played));
  if (line.note) info.append(createElement("em", null, line.note));
  const button = createElement("button", null, "Remove");
  button.type = "button";
  button.addEventListener("click", () => onRemove(line, button));
  item.append(info, button);
  return item;
}

function renderClearPage(elements, count) {
  const noun = count === 1 ? "title" : "titles";
  elements.clearHeading.textContent = `Remove all ${count} ${noun}?`;
  elements.clearConfirm.textContent = `Remove all ${count} ${noun}`;
  elements.clearConfirm.disabled = count === 0;
}

function showHistoryError(elements, error) {
  elements.error.textContent = sentence(error, HISTORY_CHANGE_ERROR);
  elements.error.hidden = false;
}

function renderHistory(elements, { lines, undo }, onRemove) {
  elements.error.hidden = true;
  elements.list.replaceChildren(...lines.map((line) => historyLineElement(line, onRemove)));
  elements.empty.hidden = lines.length > 0;
  elements.clearButton.hidden = lines.length === 0;
  elements.undoBar.hidden = undo === null;
  elements.undoText.textContent = undo === null ? "" : `${undo.line.name} removed.`;
  renderClearPage(elements, lines.length);
}

export function createHistoryScreen({ elements, navigate }) {
  async function onRemove(line, button) {
    button.disabled = true;
    const done = await controller.removeLine(line);
    if (!done) button.disabled = false;
  }

  const controller = createHistoryController({
    load: requestHistory,
    remove: requestRemove,
    restore: requestRestore,
    clear: requestClear,
    onChange: (state) => renderHistory(elements, state, onRemove),
    onError: (error) => showHistoryError(elements, error),
  });

  async function onUndo() {
    elements.undoButton.disabled = true;
    await controller.undoRemoval();
    elements.undoButton.disabled = false;
  }

  async function onClear() {
    elements.clearConfirm.disabled = true;
    const done = await controller.clearHistory();
    elements.clearConfirm.disabled = false;
    if (done) navigate("#settings-history");
  }

  if (elements.undoButton) elements.undoButton.addEventListener("click", onUndo);
  if (elements.clearConfirm) elements.clearConfirm.addEventListener("click", onClear);
  return { load: () => controller.loadHistory() };
}
