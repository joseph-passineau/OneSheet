/* The PIN screen shown when the settings are protected. */

import { createCodeEntry } from "./elements.js";

export const PIN_OPEN_ERROR = "Wrong PIN.";

export function createPinScreen(options) {
  return createCodeEntry({
    companion: options.companion,
    inputSelector: ".pin-input",
    buttonSelector: ".pin-open",
    errorSelector: ".pin-error",
    endpoint: "/api/pin/open",
    field: "pin",
    fallbackError: PIN_OPEN_ERROR,
    defaultRequest: "#settings",
    onRequest: options.onRequest,
    onOpened: options.onOpened,
  });
}
