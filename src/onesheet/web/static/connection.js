/* Live updates, with a new EventSource five seconds after one ends up closed. */

export const CLOSED = 2;
export const RECONNECT_DELAY_MS = 5000;
export const VERSION_RETRY_MS = 10 * 60 * 1000;
export const VERSION_ATTEMPT_KEY = "onesheet.version-reload";

export function readPageVersion(root = document) {
  const meta = root.querySelector('meta[name="onesheet-version"]');
  return meta ? meta.content : "";
}

function readAttempt(storage) {
  try {
    const value = JSON.parse(storage.getItem(VERSION_ATTEMPT_KEY));
    if (value && typeof value.version === "string" && Number.isFinite(value.at)) return value;
  } catch {
    // A missing or damaged record only means the page has not tried yet.
  }
  return null;
}

function writeAttempt(storage, version, at) {
  try {
    storage.setItem(VERSION_ATTEMPT_KEY, JSON.stringify({ version, at }));
  } catch {
    // Without storage the page still reloads once for this view.
  }
}

function clearAttempt(storage) {
  try {
    storage.removeItem(VERSION_ATTEMPT_KEY);
  } catch {
    // Nothing to clear when storage is unavailable.
  }
}

function attemptDelay(storage, version, now) {
  const previous = readAttempt(storage);
  if (previous === null || previous.version !== version) return 0;
  return Math.max(0, previous.at + VERSION_RETRY_MS - now);
}

export function createVersionGuard({
  pageVersion,
  reload = () => window.location.reload(),
  storage = globalThis.sessionStorage,
  now = () => Date.now(),
  schedule = (callback, delay) => window.setTimeout(callback, delay),
  editing = () => false,
}) {
  let pendingVersion = null;
  let reloadRequested = false;
  let timerPending = false;

  function attempt() {
    if (pendingVersion === null || reloadRequested || editing()) return;
    const version = pendingVersion;
    const delay = attemptDelay(storage, version, now());
    if (delay > 0) {
      if (!timerPending) {
        timerPending = true;
        schedule(() => {
          timerPending = false;
          attempt();
        }, delay);
      }
      return;
    }
    reloadRequested = true;
    pendingVersion = null;
    writeAttempt(storage, version, now());
    reload();
  }

  function check(view) {
    const version = view?.version;
    if (!version || version === pageVersion) {
      pendingVersion = null;
      clearAttempt(storage);
      return false;
    }
    pendingVersion = version;
    attempt();
    return true;
  }

  function leaveField() {
    if (pendingVersion !== null) attempt();
  }

  return { check, leaveField };
}

export function openContentStream({ createSource, onView, schedule }) {
  let stopped = false;
  let source = null;
  let reconnecting = false;

  function connect() {
    if (stopped) return;
    reconnecting = false;
    const current = createSource();
    source = current;
    current.addEventListener("content", (event) => {
      if (!stopped && source === current) onView(JSON.parse(event.data));
    });
    current.onerror = () => {
      if (stopped || source !== current || reconnecting) return;
      if (current.readyState === CLOSED) {
        current.close();
        reconnecting = true;
        schedule(() => {
          if (stopped) return;
          source = null;
          connect();
        }, RECONNECT_DELAY_MS);
      }
    };
  }

  connect();

  return function stop() {
    stopped = true;
    reconnecting = false;
    if (source !== null) {
      source.close();
      source = null;
    }
  };
}
