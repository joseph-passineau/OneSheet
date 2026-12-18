/* Display decisions that need no page, so Node can test them. */

export function posterTitle(view) {
  return view.poster?.title ?? "";
}

export function shouldPlayPowerOn(previous, next) {
  if (previous === null) return true;
  return previous.marquee !== next.marquee || posterTitle(previous) !== posterTitle(next);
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
