/* The players to follow step's checkboxes and three-second refresh. */

import { PLAYERS_REFRESH_MS } from "./setup_state.js";

function createPlayerBox(player, onTouch) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.className = "setup-player";
  input.value = player.id;
  input.checked = player.followed;
  input.addEventListener("change", () => onTouch(player.id));
  const name = document.createElement("span");
  name.textContent = player.name;
  label.append(input, name);
  return { label, input, name };
}

function updateBox(box, player, touched) {
  box.name.textContent = player.name;
  if (!touched.has(player.id)) box.input.checked = player.followed;
}

function removeMissing(boxes, touched, seen) {
  for (const [id, box] of [...boxes.entries()]) {
    if (seen.has(id)) continue;
    box.label.remove?.();
    boxes.delete(id);
    touched.delete(id);
  }
}

function makePanel(options) {
  return {
    ...options,
    list: options.companion.querySelector(".setup-players"),
    empty: options.companion.querySelector(".setup-no-players"),
    boxes: new Map(),
    touched: new Set(),
    timer: null,
    open: false,
  };
}

function addBox(panel, player) {
  const box = createPlayerBox(player, (id) => panel.touched.add(id));
  panel.boxes.set(player.id, box);
  panel.list.append(box.label);
  return box;
}

function renderPlayers(panel, players) {
  if (!panel.list) return;
  const seen = new Set();
  for (const player of players) {
    seen.add(player.id);
    const box = panel.boxes.get(player.id) ?? addBox(panel, player);
    updateBox(box, player, panel.touched);
  }
  removeMissing(panel.boxes, panel.touched, seen);
  if (panel.empty) panel.empty.hidden = players.length > 0;
}

function stopTimer(panel) {
  if (panel.timer === null) return;
  panel.cancel(panel.timer);
  panel.timer = null;
}

function scheduleNext(panel) {
  if (!panel.open) return;
  panel.timer = panel.schedule(async () => {
    panel.timer = null;
    if (!panel.open) return;
    await refreshPlayers(panel);
    scheduleNext(panel);
  }, PLAYERS_REFRESH_MS);
}

async function refreshPlayers(panel) {
  try {
    const players = await panel.requestPlayers();
    if (!panel.open) return;
    panel.onClearError();
    renderPlayers(panel, players);
  } catch (error) {
    if (!panel.open) return;
    panel.onError(error);
  }
}

function startPanel(panel) {
  panel.open = true;
  stopTimer(panel);
  void refreshPlayers(panel).then(() => scheduleNext(panel));
}

function stopPanel(panel) {
  panel.open = false;
  stopTimer(panel);
}

function selectedIds(panel) {
  return [...panel.boxes.values()].filter((box) => box.input.checked).map((box) => box.input.value);
}

export function createPlayersPanel(options) {
  const panel = makePanel(options);
  return {
    start: () => startPanel(panel),
    stop: () => stopPanel(panel),
    refresh: () => refreshPlayers(panel),
    selectedIds: () => selectedIds(panel),
    hasPlayers: () => panel.boxes.size > 0,
  };
}
