/* The "Players" settings page. */

import { ensureOk, sentence } from "./elements.js";
import { createChangeController, putSettings, SAVE_ERROR } from "./settings.js";
import { NO_PLAYERS_TEXT } from "./setup_context.js";

export const PLAYERS_LOAD_ERROR = "Could not load the players. Try again.";

async function requestPlayers() {
  const response = await fetch("/api/players");
  await ensureOk(response, PLAYERS_LOAD_ERROR);
  return response.json();
}

function playerBox(player) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.className = "settings-player";
  input.value = player.id;
  input.checked = player.followed;
  const name = document.createElement("span");
  name.textContent = player.name;
  label.append(input, name);
  return label;
}

export function renderPlayers(root, players) {
  const list = root.querySelector(".players-list");
  const empty = root.querySelector(".players-empty");
  if (list) list.replaceChildren(...players.map(playerBox));
  if (empty) {
    empty.textContent = NO_PLAYERS_TEXT;
    empty.hidden = players.length > 0;
  }
}

function selectedIds(root) {
  return [...root.querySelectorAll(".settings-player")]
    .filter((input) => input.checked)
    .map((input) => input.value);
}

function applySelected(root, ids) {
  for (const input of root.querySelectorAll(".settings-player")) {
    input.checked = ids.includes(input.value);
  }
}

export function createPlayersSettingsScreen({ companion, errorElement }) {
  let controller = null;
  async function load() {
    errorElement.hidden = true;
    controller = null;
    try {
      const players = await requestPlayers();
      renderPlayers(companion, players);
      controller = createChangeController({
        initial: selectedIds(companion),
        save: async (ids) => {
          await putSettings("players", { followed: ids });
          return ids;
        },
        apply: (ids) => applySelected(companion, ids),
        onError: (error) => {
          errorElement.textContent = sentence(error, SAVE_ERROR);
          errorElement.hidden = false;
        },
      });
    } catch (error) {
      errorElement.textContent = sentence(error, PLAYERS_LOAD_ERROR);
      errorElement.hidden = false;
    }
  }

  companion.addEventListener("change", (event) => {
    if (controller === null || !event.target.matches?.(".settings-player")) return;
    errorElement.hidden = true;
    controller.change(selectedIds(companion));
  });
  return { load };
}
