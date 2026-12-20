/* Small DOM and request helpers shared by the companion screens. */

export const CHANGE_ERROR = "The change could not be sent. Try again.";
export const PIN_REQUIRED_ERROR = "Enter the PIN.";

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function noteUnauthorized(response) {
  if (response.status !== 401) return false;
  if (unauthorizedHandler !== null) unauthorizedHandler();
  return true;
}

export async function ensureOk(response, fallback) {
  if (noteUnauthorized(response)) throw new Error(PIN_REQUIRED_ERROR);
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
