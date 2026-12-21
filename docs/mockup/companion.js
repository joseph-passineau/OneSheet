/* Mockup only: shows one screen at a time. The links between screens are in the HTML. */

const SCREENS = [
  { id: "setup-pair", label: "Setup: type the number", section: "setup-pair" },
  { id: "setup-screen", label: "Setup 1: turn the image", section: "setup-screen" },
  { id: "setup-key", label: "Setup 2: TMDB key", section: "setup-key" },
  { id: "setup-language", label: "Setup 3: language", section: "setup-language" },
  { id: "setup-rating", label: "Setup 4: rating limit", section: "setup-rating" },
  { id: "setup-players", label: "Setup 5: players", section: "setup-players" },
  { id: "now", label: "Playing, detected", section: "now", state: "cast", tab: "now" },
  { id: "now-unknown", label: "Playing, title unknown", section: "now", state: "unknown", tab: "now" },
  { id: "now-near", label: "Playing, near matches", section: "now", state: "near", tab: "now" },
  { id: "now-manual", label: "Playing, picked by hand", section: "now", state: "manual", tab: "now" },
  { id: "now-paused", label: "Paused by hand", section: "now", state: "paused", tab: "now" },
  { id: "now-idle", label: "Nothing playing", section: "now", state: "idle", tab: "now" },
  { id: "now-dark", label: "Nothing playing, dark screen", section: "now", state: "dark", tab: "now" },
  { id: "search", label: "Search", section: "search", tab: "now" },
  { id: "pin", label: "Settings: PIN", section: "pin", tab: "settings" },
  { id: "settings", label: "Settings: menu", section: "settings", tab: "settings" },
  { id: "settings-theme", label: "Theme", section: "settings-theme", tab: "settings" },
  { id: "settings-playing", label: "When something is playing", section: "settings-playing", tab: "settings" },
  { id: "settings-idle", label: "When nothing is playing", section: "settings-idle", tab: "settings" },
  { id: "settings-history", label: "History", section: "settings-history", tab: "settings" },
  { id: "settings-history-clear", label: "Remove all history", section: "settings-history-clear", tab: "settings" },
  { id: "settings-protection", label: "Burn-in protection", section: "settings-protection", tab: "settings" },
  { id: "settings-screen", label: "Screen", section: "settings-screen", tab: "settings" },
  { id: "settings-players", label: "Players", section: "settings-players", tab: "settings" },
  { id: "settings-access", label: "Language, PIN and key", section: "settings-access", tab: "settings" },
  { id: "settings-updates", label: "Updates", section: "settings-updates", tab: "settings" },
  { id: "diagnostics", label: "Diagnostics", section: "diagnostics", tab: "settings" },
  { id: "about", label: "About", section: "about", tab: "settings" },
];

const companion = document.querySelector(".companion");
const controls = document.querySelector(".controls");
const screenButtons = document.querySelector(".controls__scenarios");
const searchField = document.querySelector(".search");

function showTabs(currentTab) {
  companion.querySelector(".tabs").hidden = currentTab === undefined;
  for (const tab of companion.querySelectorAll("[data-tab]")) {
    tab.toggleAttribute("aria-current", tab.dataset.tab === currentTab);
  }
}

function showScreenFromAddress() {
  const screen = SCREENS.find(({ id }) => id === location.hash.slice(1)) ?? SCREENS[0];

  for (const section of companion.querySelectorAll("[data-screen]")) {
    section.hidden = section.dataset.screen !== screen.section;
    section.scrollTop = 0;
  }
  for (const element of companion.querySelectorAll("[data-when]")) {
    element.hidden = !element.dataset.when.split(" ").includes(screen.state);
  }
  for (const button of screenButtons.children) {
    button.setAttribute("aria-pressed", String(button.dataset.screenId === screen.id));
  }
  showTabs(screen.tab);
}

function createScreenButton({ id, label }) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.dataset.screenId = id;
  button.addEventListener("click", () => { location.hash = id; });
  return button;
}

function filterResults() {
  const query = searchField.value.trim().toLowerCase();
  const results = [...companion.querySelectorAll("[data-screen=search] .results li")];
  for (const result of results) {
    result.hidden = !result.querySelector("b").textContent.toLowerCase().includes(query);
  }
  companion.querySelector(".no-results").hidden = results.some((result) => !result.hidden);
}

function removeFromHistory(item) {
  const undo = companion.querySelector(".undo");
  item.hidden = true;
  undo.hidden = false;
  undo.querySelector(".undo__text").textContent = `${item.querySelector("b").textContent} removed.`;
  undo.querySelector("button").onclick = () => {
    item.hidden = false;
    undo.hidden = true;
  };
}

for (const item of companion.querySelectorAll(".history li")) {
  item.querySelector("button").addEventListener("click", () => removeFromHistory(item));
}

screenButtons.append(...SCREENS.map(createScreenButton));
searchField.addEventListener("input", filterResults);
filterResults();

document.addEventListener("keydown", (event) => {
  const isTyping = event.target.matches("input, select");
  if (event.key.toLowerCase() === "h" && !isTyping) controls.hidden = !controls.hidden;
});

window.addEventListener("hashchange", showScreenFromAddress);
showScreenFromAddress();
