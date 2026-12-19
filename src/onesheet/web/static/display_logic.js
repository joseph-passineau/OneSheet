/* Display decisions that need no page, so Node can test them. */

export function posterTitle(view) {
  return view.poster?.title ?? "";
}

export function shouldPlayPowerOn(previous, next) {
  if (next.state === "dark") return false;
  if (previous === null) return true;
  return previous.marquee !== next.marquee || posterTitle(previous) !== posterTitle(next);
}

export function allowsPosterFailureNotice(view) {
  return view.state === "now-playing" || view.state === "intermission";
}

export function posterFailureState(state, poster, now = Date.now()) {
  return {
    ...state,
    pendingUrl: null,
    failedUrl: poster.url,
    failedAt: now,
  };
}

export function qrCodeUrl(address) {
  if (address === null || address === undefined || address === "") return "/code.svg";
  return `/code.svg?address=${encodeURIComponent(address)}`;
}

export const POSTER_RETRY_MS = 60000;

export function createPosterState() {
  return { shownUrl: null, pendingUrl: null, failedUrl: null, failedAt: null };
}

function loadState(state, poster) {
  return {
    ...state,
    pendingUrl: poster.url,
    failedUrl: null,
    failedAt: null,
  };
}

export function decidePoster(state, poster, now = Date.now()) {
  if (poster.url === state.shownUrl) {
    return {
      action: "keep",
      state: { ...state, pendingUrl: null, failedUrl: null, failedAt: null },
    };
  }
  if (poster.url === state.pendingUrl) {
    return { action: "wait", state };
  }
  if (poster.url === state.failedUrl) {
    if (typeof state.failedAt === "number" && now - state.failedAt >= POSTER_RETRY_MS) {
      return { action: "load", state: loadState(state, poster) };
    }
    return { action: "failure", state };
  }
  return { action: "load", state: loadState(state, poster) };
}

export function createPosterLoader(createImage) {
  let generation = 0;

  function invalidate() {
    generation += 1;
  }

  function load(poster, callbacks) {
    generation += 1;
    const current = generation;
    const image = createImage();
    image.onload = () => {
      if (current === generation) callbacks.onLoaded(image);
    };
    image.onerror = () => {
      if (current === generation) callbacks.onFailed(image);
    };
    image.src = poster.url;
  }

  return { invalidate, load };
}
