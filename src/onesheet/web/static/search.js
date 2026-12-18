/* Search timing and ignoring answers to older searches. */

export const SEARCH_DELAY_MS = 300;
export const MIN_SEARCH_LENGTH = 2;

export function createSearchController({ search, onResults, onError, onClear, schedule, cancel }) {
  let timerId = null;
  let generation = 0;

  function clearTimer() {
    if (timerId !== null) {
      cancel(timerId);
      timerId = null;
    }
  }

  async function run(term, current) {
    try {
      const results = await search(term);
      if (current === generation) onResults(results, term);
    } catch (error) {
      if (current === generation) onError(error, term);
    }
  }

  function input(value) {
    clearTimer();
    generation += 1;
    const term = value.trim();
    if (term.length < MIN_SEARCH_LENGTH) {
      onClear();
      return;
    }
    const current = generation;
    timerId = schedule(() => {
      timerId = null;
      if (current === generation) run(term, current);
    }, SEARCH_DELAY_MS);
  }

  return { input };
}
