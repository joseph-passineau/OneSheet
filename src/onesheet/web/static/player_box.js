/* One player's checkbox, shared by setup and the Players settings page. */

export function createPlayerBox(player, className, onTouch) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.className = className;
  input.value = player.id;
  input.checked = player.followed;
  input.addEventListener("change", () => onTouch?.(player.id));
  const name = document.createElement("span");
  name.textContent = player.name;
  label.append(input, name);
  return { label, input, name };
}
