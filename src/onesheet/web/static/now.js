/* The companion's display screen. */

import {
  CHANGE_ERROR,
  createElement,
  linesParagraph,
  posterNode,
  sendChange,
  sentence,
  setAllButtonsDisabled,
} from "./elements.js";

const ACTION_URLS = {
  pause: "/api/pick/pause",
  resume: "/api/pick/resume",
  end: "/api/pick/end",
  light_up: "/api/light-up",
};
const NOW_BUTTONS = {
  detected: [{ label: "Pick another title", href: "#search" }],
  manual: [
    { label: "Pause", action: "pause", primary: true },
    { label: "It's over", action: "end" },
    { label: "Pick another title", href: "#search" },
  ],
  paused: [
    { label: "Resume", action: "resume", primary: true },
    { label: "It's over", action: "end" },
    { label: "Pick another title", href: "#search" },
  ],
  unknown: [{ label: "Pick a title", href: "#search", primary: true }],
  idle: [{ label: "Pick a title", href: "#search", primary: true }],
  nothing: [{ label: "Pick a title", href: "#search", primary: true }],
  near: [{ label: "None of these, search", href: "#search" }],
};
const CURRENT_KINDS = new Set(["detected", "manual", "paused", "idle"]);

function currentBlock(view) {
  const article = createElement("article", "current");
  const info = createElement("div");
  article.append(posterNode(view.poster_url));
  info.append(createElement("h2", null, view.title));
  if (view.meta) info.append(createElement("p", null, view.meta));
  if (view.lines.length) info.append(linesParagraph(view.lines));
  article.append(info);
  return article;
}

function nothingBlock(view) {
  const article = createElement("article", "current");
  const info = createElement("div");
  for (const line of view.lines) info.append(createElement("p", null, line));
  article.append(info);
  return article;
}

function questionBlock(view) {
  const article = createElement("article", "question");
  if (view.heading) article.append(createElement("h2", null, view.heading));
  for (const line of view.lines) article.append(createElement("p", null, line));
  return article;
}

function nearBlock(context, view) {
  const container = createElement("div");
  if (view.heading) container.append(createElement("h2", null, view.heading));
  for (const line of view.lines) container.append(createElement("p", null, line));
  const list = createElement("ul", "results");
  for (const suggestion of view.suggestions) {
    list.append(context.optionItem(suggestion, context.nowError));
  }
  container.append(list);
  return container;
}

function viewBlock(context, view) {
  if (CURRENT_KINDS.has(view.kind)) return currentBlock(view);
  if (view.kind === "near") return nearBlock(context, view);
  if (view.kind === "nothing") return nothingBlock(view);
  return questionBlock(view);
}

async function runAction(context, button, action) {
  if (context.isBusy()) return;
  context.setBusy(true);
  button.disabled = true;
  context.nowError.hidden = true;
  try {
    await sendChange(ACTION_URLS[action]);
  } catch (error) {
    context.nowError.textContent = sentence(error, CHANGE_ERROR);
    context.nowError.hidden = false;
  } finally {
    context.setBusy(false);
  }
}

function buildButton(context, spec) {
  const className = spec.primary ? "button button--primary" : "button";
  if (spec.href) {
    const link = createElement("a", className, spec.label);
    link.href = spec.href;
    return link;
  }
  const button = createElement("button", className, spec.label);
  button.type = "button";
  button.disabled = context.isBusy();
  button.addEventListener("click", () => runAction(context, button, spec.action));
  return button;
}

function buttonsFor(view) {
  const specs = (NOW_BUTTONS[view.kind] ?? []).map((spec) => ({ ...spec }));
  if (view.kind === "nothing" && view.can_light_up) {
    for (const spec of specs) spec.primary = false;
    specs.unshift({
      label: "Light up for 30 minutes",
      action: "light_up",
      primary: true,
    });
  }
  return specs;
}

function renderNow(context, view) {
  context.nowContent.replaceChildren();
  context.nowError.hidden = true;
  context.nowContent.append(viewBlock(context, view));
  for (const spec of buttonsFor(view)) {
    context.nowContent.append(buildButton(context, spec));
  }
  if (view.hint) context.nowContent.append(createElement("p", "hint", view.hint));
  if (context.isBusy()) setAllButtonsDisabled(context.companion, true);
}

export function createNowScreen({ companion, nowContent, nowError, isBusy, setBusy, optionItem }) {
  const context = { companion, nowContent, nowError, isBusy, setBusy, optionItem };
  return { renderNow: (view) => renderNow(context, view) };
}
