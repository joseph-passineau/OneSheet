/* The number screen shown before the first setup. */

import { createCodeEntry } from "./elements.js";

export const PAIR_OPEN_ERROR = "Wrong number. Look at the display.";

export function createPairScreen(options) {
  return createCodeEntry({
    companion: options.companion,
    inputSelector: ".pair-input",
    buttonSelector: ".pair-open",
    errorSelector: ".pair-error",
    endpoint: "/api/pairing/open",
    field: "number",
    fallbackError: PAIR_OPEN_ERROR,
    defaultRequest: null,
    onRequest: options.onRequest,
    onOpened: options.onOpened,
  });
}
