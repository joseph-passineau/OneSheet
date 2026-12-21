/* Small DOM and request helpers shared by the companion screens. */

export const CHANGE_ERROR = "The change could not be sent. Try again.";
export const PIN_REQUIRED_ERROR = "Enter the PIN.";

let unauthorizedHandler = null;

export class UnauthorizedError extends Error {
  constructor(reason) {
    super(PIN_REQUIRED_ERROR);
    this.name = "UnauthorizedError";
    this.reason = reason;
  }
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export async function responseReason(response) {
  try {
    const body = await response.json();
    return typeof body?.reason === "string" ? body.reason : null;
  } catch {
    return null;
  }
}

async function notifyUnauthorized(response) {
  const reason = await responseReason(response);
  if (unauthorizedHandler !== null) unauthorizedHandler(reason);
  return reason;
}

export async function noteUnauthorized(response) {
  if (response.status !== 401) return false;
  await notifyUnauthorized(response);
  return true;
}

export async function ensureOk(response, fallback) {
  if (response.status === 401) {
    throw new UnauthorizedError(await notifyUnauthorized(response));
  }
  if (!response.ok) throw new Error(await responseError(response, fallback));
  return response;
}

export function createElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = text;
  return element;
}

export function posterNode(url, className) {
  if (url) {
    const image = document.createElement("img");
    image.src = url;
    image.alt = "";
    if (className) image.className = className;
    return image;
  }
  return createElement("span", "no-poster", "");
}

export function sentence(error, fallback) {
  if (error instanceof Error && error.message.trim().endsWith(".")) {
    return error.message.trim();
  }
  return fallback;
}

export function showError(element, error, fallback) {
  if (!element) return;
  element.textContent = sentence(error, fallback);
  element.hidden = false;
}

export function clearError(element) {
  if (!element) return;
  element.hidden = true;
}

export async function responseError(response, fallback) {
  try {
    const body = await response.json();
    if (typeof body.detail === "string" && body.detail.trim()) return body.detail;
    return fallback;
  } catch {
    return fallback;
  }
}

export async function sendChange(url, body, fallback = CHANGE_ERROR) {
  const options = { method: "POST" };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(await responseError(response, fallback));
  return response;
}

function clearCodeInput(panel) {
  if (panel.input) panel.input.value = "";
}

async function attemptCode(panel, value) {
  const response = await fetch(panel.endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ [panel.field]: value }),
  });
  if (response.ok) return { ok: true, message: null };
  return { ok: false, message: await responseError(response, panel.fallbackError) };
}

async function openCode(panel) {
  if (panel.busy) return;
  panel.busy = true;
  if (panel.button) panel.button.disabled = true;
  clearError(panel.error);
  try {
    const result = await attemptCode(panel, panel.input ? panel.input.value : "");
    if (!result.ok) {
      clearCodeInput(panel);
      showError(panel.error, new Error(result.message), panel.fallbackError);
      return;
    }
    clearCodeInput(panel);
    clearError(panel.error);
    if (panel.onOpened) panel.onOpened(panel.requested);
  } catch (failure) {
    clearCodeInput(panel);
    showError(panel.error, failure, panel.fallbackError);
  } finally {
    panel.busy = false;
    if (panel.button) panel.button.disabled = false;
  }
}

function requestCode(panel, value) {
  panel.requested = value || panel.defaultRequest;
  clearCodeInput(panel);
  clearError(panel.error);
  if (panel.onRequest) panel.onRequest();
}

export function createCodeEntry(options) {
  const companion = options.companion;
  const panel = {
    input: companion.querySelector(options.inputSelector),
    button: companion.querySelector(options.buttonSelector),
    error: companion.querySelector(options.errorSelector),
    endpoint: options.endpoint,
    field: options.field,
    fallbackError: options.fallbackError,
    defaultRequest: options.defaultRequest ?? null,
    onRequest: options.onRequest,
    onOpened: options.onOpened,
    requested: options.defaultRequest ?? null,
    busy: false,
  };
  panel.button?.addEventListener("click", () => void openCode(panel));
  panel.input?.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    void openCode(panel);
  });
  return {
    requestPage: (value) => requestCode(panel, value),
    open: () => openCode(panel),
    showError: (message) => showError(panel.error, new Error(message), panel.fallbackError),
  };
}

export function linesParagraph(lines) {
  const paragraph = createElement("p");
  lines.forEach((line, index) => {
    if (index > 0) paragraph.append(document.createElement("br"));
    paragraph.append(document.createTextNode(line));
  });
  return paragraph;
}

export function setAllButtonsDisabled(companion, disabled) {
  const buttons = companion.querySelectorAll("button.button, button.result");
  for (const button of buttons) button.disabled = disabled;
}
