/* The settings menu and the change controller. */

import { responseError, sentence } from "./elements.js";

export const SAVE_ERROR = "Could not save the setting. Try again.";
export const LOAD_ERROR = "Could not load the settings. Try again.";

export async function requestSettings() {
  const response = await fetch("/api/settings");
  if (!response.ok) throw new Error(await responseError(response, LOAD_ERROR));
  return response.json();
}

export async function putSettings(page, values) {
  const response = await fetch(`/api/settings/${page}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(values),
  });
  if (!response.ok) throw new Error(await responseError(response, SAVE_ERROR));
  return response;
}

async function saveResult(save, value) {
  try {
    await save(value);
    return { ok: true, error: null };
  } catch (error) {
    return { ok: false, error };
  }
}

export function createChangeController({ initial, save, apply, onError }) {
  let confirmed = initial;
  let latest = initial;
  let pending = null;
  let saving = false;
  let waiters = [];

  function rollback(error) {
    latest = confirmed;
    apply(confirmed);
    onError(error);
  }

  async function saveNext() {
    const next = pending;
    pending = null;
    const result = await saveResult(save, next);
    if (result.ok) confirmed = next;
    else if (pending === null) rollback(result.error);
  }

  async function savePending() {
    saving = true;
    try {
      while (pending !== null) await saveNext();
    } finally {
      saving = false;
      for (const resolve of waiters) resolve();
      waiters = [];
    }
  }

  function change(next) {
    latest = next;
    pending = next;
    apply(next);
    const promise = new Promise((resolve) => waiters.push(resolve));
    if (!saving) void savePending();
    return promise;
  }

  return {
    change,
    get values() {
      return latest;
    },
  };
}

async function loadSettingsPage(holder, companion, errorElement, page, write) {
  errorElement.hidden = true;
  holder.controller = null;
  try {
    const body = await requestSettings();
    const values = body.values[page];
    write(companion, values);
    holder.controller = createChangeController({
      initial: values,
      save: (next) => putSettings(page, next),
      apply: (next) => write(companion, next),
      onError: (error) => {
        errorElement.textContent = sentence(error, SAVE_ERROR);
        errorElement.hidden = false;
      },
    });
  } catch (error) {
    errorElement.textContent = sentence(error, LOAD_ERROR);
    errorElement.hidden = false;
  }
}

export function createSettingsPage({
  companion,
  errorElement,
  page,
  selector,
  read,
  write,
  refuse = () => null,
}) {
  const holder = { controller: null };
  function handleChange(event) {
    if (holder.controller === null || !event.target.matches?.(selector)) return;
    const next = read(companion);
    const refusal = refuse(next);
    if (refusal !== null && refusal !== undefined) {
      write(companion, holder.controller.values);
      errorElement.textContent = refusal;
      errorElement.hidden = false;
      return;
    }
    errorElement.hidden = true;
    holder.controller.change(next);
  }
  companion.addEventListener("change", handleChange);
  return {
    load: () => loadSettingsPage(holder, companion, errorElement, page, write),
  };
}

function showError(errorElement, error) {
  errorElement.textContent = sentence(error, LOAD_ERROR);
  errorElement.hidden = false;
}

export function createSettingsMenu({ companion, errorElement }) {
  async function load() {
    errorElement.hidden = true;
    try {
      const body = await requestSettings();
      for (const line of companion.querySelectorAll("[data-page-line]")) {
        const page = body.pages.find((item) => item.page === line.dataset.pageLine);
        line.textContent = page ? page.line : "";
      }
    } catch (error) {
      showError(errorElement, error);
    }
  }

  return { load };
}
