/* Mockup only: switches scenarios. The real display gets its data from the service. */

const DISPLAY_WIDTH = 1080;
const DISPLAY_HEIGHT = 1920;

const display = document.querySelector(".display");
const screenArea = document.querySelector(".screen");
const controls = document.querySelector(".controls");
const themeSelect = document.querySelector(".controls__theme select");
const scenarioButtons = document.querySelector(".controls__scenarios");

function createElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function createFact([name, value]) {
  const fact = document.createElement("div");
  fact.append(createElement("dt", name), createElement("dd", value));
  return fact;
}

/* Long labels, such as translations, shrink to stay inside the marquee. */
function fitMarquee() {
  const line = display.querySelector(".marquee__line");
  const text = display.querySelector(".marquee__text");
  line.style.setProperty("--marquee-fit", 1);
  if (text.offsetWidth === 0) return; // Hidden, so there is nothing to measure yet.
  line.style.setProperty("--marquee-fit", Math.min(1, line.clientWidth / text.offsetWidth));
}

function renderMarquee(label) {
  display.querySelector(".marquee__text").textContent = label;
  fitMarquee();
}

function renderPoster(content) {
  const poster = display.querySelector(".poster");
  poster.hidden = content === undefined;
  if (poster.hidden) return;

  const { file, title } = content;
  poster.src = `posters/${file}`;
  poster.alt = title;
}

function createNoticeCode(code) {
  const element = createElement("strong", code);
  element.className = "notice__code";
  return element;
}

function createNoticeLine({ text, address, code }) {
  const line = createElement("p", text);
  if (address) line.append(createElement("strong", address));
  if (code) line.append(createNoticeCode(code));
  return line;
}

function renderNotice(content) {
  const notice = display.querySelector(".notice");
  notice.hidden = content === undefined;
  if (notice.hidden) return;

  notice.querySelector(".notice__heading").textContent = content.heading;
  notice.querySelector(".notice__qr").hidden = !content.showQr;
  notice.querySelector(".notice__lines").replaceChildren(...content.lines.map(createNoticeLine));
}

function renderAsk(content) {
  const ask = display.querySelector(".ask");
  ask.hidden = content === undefined;
  if (ask.hidden) return;

  ask.querySelector(".ask__question").textContent = content.question;
  ask.querySelector(".ask__detail").textContent = content.detail;
}

function renderFooter({ facts = {}, message = "", progress, ask }) {
  renderAsk(ask);

  const factElements = Object.entries(facts).map(createFact);
  display.querySelector(".facts").replaceChildren(...factElements);
  display.querySelector(".facts").hidden = factElements.length === 0;
  display.querySelector(".message__text").textContent = message;
  display.querySelector(".message").hidden = message === "";
  display.querySelector(".progress").hidden = progress === undefined;
  display.querySelector(".progress").style.setProperty("--progress", progress ?? 0);
}

function replayPowerOn() {
  display.classList.remove("is-powering-on");
  void display.offsetWidth; // Restarts the CSS animation.
  display.classList.add("is-powering-on");
}

function showScenario(id) {
  const scenario = SCENARIOS[id];
  display.dataset.state = scenario.state;
  renderMarquee(scenario.marquee);
  renderPoster(scenario.poster);
  renderNotice(scenario.notice);
  renderFooter(scenario);
  replayPowerOn();

  for (const button of scenarioButtons.children) {
    button.setAttribute("aria-pressed", String(button.dataset.scenario === id));
  }
}

function showScenarioFromAddress() {
  const id = location.hash.slice(1);
  showScenario(id in SCENARIOS ? id : Object.keys(SCENARIOS)[0]);
}

function showTheme(theme) {
  display.dataset.theme = theme;
  showScenarioFromAddress(); // Letter sizes depend on the theme.
}

function createScenarioButton([id, { label }]) {
  const button = createElement("button", label);
  button.type = "button";
  button.dataset.scenario = id;
  button.addEventListener("click", () => { location.hash = id; });
  return button;
}

function fitDisplay() {
  const scale = Math.min(
    screenArea.clientWidth / DISPLAY_WIDTH,
    screenArea.clientHeight / DISPLAY_HEIGHT,
  );
  display.style.setProperty("--scale", scale);
  fitMarquee(); // A display that was hidden can only be measured now.
}

scenarioButtons.append(...Object.entries(SCENARIOS).map(createScenarioButton));

for (const checkbox of controls.querySelectorAll("[data-toggle]")) {
  checkbox.addEventListener("change", () => {
    display.classList.toggle(checkbox.dataset.toggle, checkbox.checked);
  });
}

document.addEventListener("keydown", (event) => {
  if (event.key.toLowerCase() === "h") controls.hidden = !controls.hidden;
});

new ResizeObserver(fitDisplay).observe(screenArea);
window.addEventListener("hashchange", showScenarioFromAddress);
themeSelect.addEventListener("change", () => showTheme(themeSelect.value));

const options = new URLSearchParams(location.search);
const requestedTheme = options.get("theme");
if ([...themeSelect.options].some(({ value }) => value === requestedTheme)) {
  themeSelect.value = requestedTheme;
}
controls.hidden = options.has("preview"); // Used by the companion's theme picker.
if (options.has("guide")) {
  themeSelect.querySelector('option[value="classic"]').remove();
  themeSelect.closest(".controls__theme").hidden = true;
  controls.querySelector(".controls__note").hidden = true;
}
showTheme(themeSelect.value);
