/* The Diagnostics settings page. */

import { createElement, ensureOk, sentence } from "./elements.js";

export const DIAGNOSTICS_LOAD_ERROR = "Could not load the diagnostics. Try again.";

export function formatAgo(seconds) {
  if (seconds === null || seconds === undefined) return "no message yet";
  const units = [
    [3600, "hour"],
    [60, "minute"],
    [1, "second"],
  ];
  for (const [size, name] of units) {
    if (seconds < size) continue;
    const count = Math.floor(seconds / size);
    return `${count} ${name}${count === 1 ? "" : "s"} ago`;
  }
  return "0 seconds ago";
}

function summaryFor(player) {
  const ago =
    player.seconds_since_message === null || player.seconds_since_message === undefined
      ? "no message yet"
      : `last message ${formatAgo(player.seconds_since_message)}`;
  const reported = player.title_reported ? "title reported" : "no title reported";
  return [player.app, ago, reported].filter(Boolean).join(" \u00b7 ");
}

function messageBlock(message) {
  const block = document.createElement("pre");
  block.textContent = message.text;
  block.tabIndex = 0;
  return block;
}

function playerBlock(player) {
  const article = createElement("article", "diagnostic-player");
  article.append(createElement("h2", null, player.name));
  article.append(createElement("p", null, summaryFor(player)));
  for (const message of player.messages ?? []) article.append(messageBlock(message));
  return article;
}

function renderPlayers(container, empty, players) {
  if (container) container.replaceChildren(...players.map(playerBlock));
  if (empty) empty.hidden = players.length > 0;
}

function showError(errorElement, error, fallback) {
  if (!errorElement) return;
  errorElement.textContent = sentence(error, fallback);
  errorElement.hidden = false;
}

async function loadDiagnostics(panel) {
  if (panel.error) panel.error.hidden = true;
  try {
    const response = await fetch("/api/diagnostics/players");
    await ensureOk(response, DIAGNOSTICS_LOAD_ERROR);
    const players = await response.json();
    renderPlayers(panel.container, panel.empty, players);
  } catch (error) {
    showError(panel.error, error, DIAGNOSTICS_LOAD_ERROR);
  }
}

export function createDiagnosticsScreen({ companion, errorElement }) {
  const panel = {
    container: companion.querySelector(".diagnostics-players"),
    empty: companion.querySelector(".diagnostics-empty"),
    error: errorElement,
  };
  companion.querySelector(".diagnostics-download")?.addEventListener("click", () => {
    window.location.href = "/api/diagnostics";
  });
  return { load: () => loadDiagnostics(panel) };
}
