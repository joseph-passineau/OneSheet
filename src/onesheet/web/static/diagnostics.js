/* The Diagnostics settings page. */

import { createElement, ensureOk, sentence } from "./elements.js";

export const DIAGNOSTICS_LOAD_ERROR = "Could not load the diagnostics. Try again.";
export const DIAGNOSTICS_DOWNLOAD_ERROR = "Could not make the report. Try again.";
export const PREPARING_TEXT = "Preparing the file\u2026";
export const DOWNLOAD_TEXT = "Download the file";
const DEFAULT_REPORT_NAME = "onesheet-report.zip";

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

function reportName(response) {
  const disposition = response.headers?.get?.("content-disposition") ?? "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  return match ? match[1] : DEFAULT_REPORT_NAME;
}

function saveFile(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

async function downloadReport(panel) {
  if (panel.busy) return;
  panel.busy = true;
  if (panel.downloadError) panel.downloadError.hidden = true;
  if (panel.download) {
    panel.download.disabled = true;
    panel.download.textContent = PREPARING_TEXT;
  }
  try {
    const response = await fetch("/api/diagnostics");
    await ensureOk(response, DIAGNOSTICS_DOWNLOAD_ERROR);
    saveFile(await response.blob(), reportName(response));
  } catch (error) {
    showError(panel.downloadError, error, DIAGNOSTICS_DOWNLOAD_ERROR);
  } finally {
    panel.busy = false;
    if (panel.download) {
      panel.download.disabled = false;
      panel.download.textContent = DOWNLOAD_TEXT;
    }
  }
}

export function createDiagnosticsScreen({ companion, errorElement }) {
  const panel = {
    container: companion.querySelector(".diagnostics-players"),
    empty: companion.querySelector(".diagnostics-empty"),
    error: errorElement,
    download: companion.querySelector(".diagnostics-download"),
    downloadError: companion.querySelector(".diagnostics-download-error"),
    busy: false,
  };
  panel.download?.addEventListener("click", () => void downloadReport(panel));
  return { load: () => loadDiagnostics(panel) };
}
