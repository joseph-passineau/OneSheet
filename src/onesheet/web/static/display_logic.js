/* Display decisions that need no page, so Node can test them. */

export const POSTER_RETRY_MS = 60000;
export const POSTER_LOAD_TIMEOUT_MS = 10000;
export const POSTER_FADE_MS = 3000;

export function posterTitle(view) {
  return view?.poster?.title ?? "";
}

function posterIdentity(poster) {
  if (poster === null || poster === undefined) return "";
  if (typeof poster.id === "string" && poster.id.length > 0) return poster.id;
  return poster.title ?? "";
}

export function displayFlags(view) {
  return {
    dimmed: view?.dimmed === true,
    shift: view?.shift !== false,
  };
}

export function shouldPlayPowerOn(previous, next) {
  if (next.state === "dark") return false;
  if (previous === null) return true;
  return (
    previous.marquee !== next.marquee ||
    posterIdentity(previous.poster) !== posterIdentity(next.poster)
  );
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

class DisplayController {
  constructor({ loader, schedule, cancel, onApply, onFade, onFailure }) {
    this.loader = loader;
    this.schedule = schedule;
    this.cancel = cancel;
    this.onApply = onApply;
    this.onFade = onFade;
    this.onFailure = onFailure;
    this.generation = 0;
    this.shownView = null;
    this.shownPosterUrl = null;
    this.pending = null;
    this.fade = null;
    this.retryTimer = null;
  }

  cancelTimer(id) {
    if (id !== null && id !== undefined) this.cancel(id);
  }

  clearPending() {
    if (this.pending !== null) {
      this.cancelTimer(this.pending.timeout);
      this.pending = null;
    }
  }

  clearRetry() {
    if (this.retryTimer !== null) {
      this.cancel(this.retryTimer);
      this.retryTimer = null;
    }
  }

  clearAll() {
    this.clearRetry();
    this.clearPending();
    this.fade = null;
    this.loader.invalidate();
  }

  scheduleRetry(view, token) {
    this.clearRetry();
    this.retryTimer = this.schedule(() => {
      this.retryTimer = null;
      if (token !== this.generation) return;
      this.accept(view);
    }, POSTER_RETRY_MS);
  }

  previousWasIdlePoster() {
    if (this.shownPosterUrl === null || this.shownView === null) return false;
    return this.shownView.state === "idle" && this.shownView.poster !== null;
  }

  fullFailed(view, token) {
    if (token !== this.generation) return;
    this.clearPending();
    this.loader.invalidate();
    const keepPrevious = view.state === "idle" && this.previousWasIdlePoster();
    if (!keepPrevious) {
      this.shownView = view;
      this.shownPosterUrl = null;
      this.onFailure(view);
    }
    this.scheduleRetry(view, token);
  }

  startFullLoad(view, token) {
    const poster = view.poster;
    const timeout = this.schedule(() => {
      if (token !== this.generation || this.pending === null) return;
      if (this.pending.url !== poster.url) return;
      this.fullFailed(this.pending.view, token);
    }, POSTER_LOAD_TIMEOUT_MS);
    this.pending = { view, url: poster.url, timeout };
    this.loader.load(poster, {
      onLoaded: () => this.fullLoaded(token, poster),
      onFailed: () => {
        if (token !== this.generation || this.pending === null) return;
        if (this.pending.url !== poster.url) return;
        this.fullFailed(this.pending.view, token);
      },
    });
  }

  fullLoaded(token, poster) {
    if (token !== this.generation || this.pending === null) return;
    if (this.pending.url !== poster.url) return;
    const target = this.pending.view;
    this.clearPending();
    this.shownView = target;
    this.shownPosterUrl = poster.url;
    this.onApply(target, { keepPoster: false });
  }

  startFadeLoad(view, poster, token) {
    this.fade = { view, url: poster.url };
    this.loader.load(poster, {
      onLoaded: () => this.fadeLoaded(token, poster),
      onFailed: () => this.fadeFailed(view, token, poster),
    });
  }

  fadeLoaded(token, poster) {
    if (token !== this.generation || this.fade === null) return;
    if (this.fade.url !== poster.url) return;
    const target = this.fade.view;
    this.fade = null;
    this.shownView = target;
    this.shownPosterUrl = poster.url;
    this.onFade(target);
  }

  fadeFailed(view, token, poster) {
    if (token !== this.generation || this.fade === null) return;
    if (this.fade.url !== poster.url) return;
    this.fade = null;
    this.scheduleRetry(view, token);
  }

  reusePending(view, poster) {
    if (poster === null || this.pending === null) return false;
    if (this.pending.url !== poster.url) return false;
    if (posterIdentity(this.pending.view.poster) !== posterIdentity(poster)) return false;
    this.clearRetry();
    this.pending.view = view;
    return true;
  }

  isSameTitle(poster) {
    if (this.shownPosterUrl === null || this.shownView === null) return false;
    if (this.shownView.poster === null) return false;
    return posterIdentity(this.shownView.poster) === posterIdentity(poster);
  }

  showSameTitle(view, poster, token) {
    this.shownView = view;
    this.onApply(view, { keepPoster: true });
    if (this.shownPosterUrl === poster.url) return;
    this.startFadeLoad(view, poster, token);
  }

  accept(view) {
    const poster = view.poster ?? null;
    if (this.reusePending(view, poster)) return;
    this.clearAll();
    this.generation += 1;
    const token = this.generation;
    if (view.state === "dark" || poster === null) {
      this.shownView = view;
      this.shownPosterUrl = null;
      this.onApply(view, { keepPoster: false });
      return;
    }
    if (this.isSameTitle(poster)) {
      this.showSameTitle(view, poster, token);
      return;
    }
    this.startFullLoad(view, token);
  }
}

export function createDisplayController(options) {
  return new DisplayController(options);
}
