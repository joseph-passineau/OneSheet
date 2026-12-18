/* Live updates, with a new EventSource five seconds after one ends up closed. */

export const CLOSED = 2;
export const RECONNECT_DELAY_MS = 5000;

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
