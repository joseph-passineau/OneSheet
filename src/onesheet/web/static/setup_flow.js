/* The start of setup, the number screen and the PIN guard. */

import { setUnauthorizedHandler } from "./elements.js";
import { createPairScreen } from "./pair_screen.js";
import { createPinScreen } from "./pin_screen.js";
import { createSetupController } from "./setup.js";
import { PAIR_SCREEN_ID } from "./setup_context.js";
import { setupScreenId, setupStepForScreen } from "./setup_state.js";

export const CONTINUE_ERROR = "Could not continue. Try again.";

class SetupFlow {
  constructor({ companion, tabs, displayOnlyScreen, showScreen }) {
    this.tabs = tabs;
    this.displayOnlyScreen = displayOnlyScreen;
    this.showCompanionScreen = showScreen;
    this.active = false;
    this.pendingPinHash = "#settings";
    this.pinScreen = createPinScreen({
      companion,
      onRequest: () => this.showHash("#pin"),
      onOpened: (hash) => this.showHash(hash),
    });
    this.pairScreen = createPairScreen({
      companion,
      onRequest: () => this.showHash(`#${PAIR_SCREEN_ID}`),
      onOpened: () => void this.finishPairing(),
    });
    this.setup = createSetupController({
      companion,
      onShowScreen: (screenId) => this.onShowScreen(screenId),
      onDone: () => this.onDone(),
    });
    setUnauthorizedHandler((reason) => this.handleUnauthorized(reason));
  }

  showHash(hash) {
    window.history.replaceState(null, "", hash);
    this.showCompanionScreen();
  }

  showSetupStep(step) {
    const screenId = setupScreenId(step);
    if (window.location.hash !== `#${screenId}`) {
      window.history.replaceState(null, "", `#${screenId}`);
    }
    this.displayOnlyScreen(screenId);
    this.setup.onShown(step);
  }

  onShowScreen(screenId) {
    if (screenId === PAIR_SCREEN_ID) {
      this.pairScreen.requestPage();
      return;
    }
    const step = setupStepForScreen(screenId);
    if (step) this.showSetupStep(step);
  }

  onDone() {
    this.active = false;
    if (this.tabs) this.tabs.hidden = false;
    window.location.hash = "#now";
    this.showCompanionScreen();
  }

  openPinScreen() {
    const wasSetup = this.active;
    if (wasSetup) {
      this.setup.stop();
      this.active = false;
      if (this.tabs) this.tabs.hidden = false;
    }
    const current = window.location.hash.slice(1);
    const target = !wasSetup && current && current !== "pin" ? `#${current}` : this.pendingPinHash;
    this.pendingPinHash = target;
    this.pinScreen.requestPage(target);
  }

  handleUnauthorized(reason) {
    if (reason === "pairing") {
      if (this.active) this.setup.requirePairing();
      else void this.startSetup();
    } else if (reason === "pin") {
      this.openPinScreen();
    }
  }

  leaveSetup() {
    this.active = false;
    if (this.tabs) this.tabs.hidden = false;
    this.showCompanionScreen();
  }

  enterStep(step) {
    this.active = true;
    if (this.tabs) this.tabs.hidden = true;
    this.setup.begin();
    this.showSetupStep(step);
  }

  finishToDisplay() {
    this.active = false;
    this.setup.returnStep = null;
    if (this.tabs) this.tabs.hidden = false;
    window.location.hash = "#now";
    this.showCompanionScreen();
  }

  async finishPairing() {
    let result;
    try {
      result = await this.setup.resumeAfterPairing();
    } catch {
      this.pairScreen.showError(CONTINUE_ERROR);
      return;
    }
    if (result.pairing) {
      this.pairScreen.requestPage();
    } else if (result.done) {
      this.finishToDisplay();
    } else {
      this.enterStep(result.step);
    }
  }

  async startSetup() {
    let result = null;
    try {
      result = await this.setup.load();
    } catch {
      // The ordinary companion screen still opens when setup cannot be loaded.
    }
    if (result === null || result.done) {
      this.leaveSetup();
      return;
    }
    this.active = true;
    if (this.tabs) this.tabs.hidden = true;
    this.setup.begin();
    if (result.pairing) {
      this.pairScreen.requestPage();
    } else {
      this.showSetupStep(result.step);
    }
  }

  showSetupScreen(requested) {
    if (this.setup.pairing || requested === PAIR_SCREEN_ID) {
      if (requested !== PAIR_SCREEN_ID) {
        window.history.replaceState(null, "", `#${PAIR_SCREEN_ID}`);
      }
      this.displayOnlyScreen(PAIR_SCREEN_ID);
      return;
    }
    const resolved = this.setup.resolveScreen(requested);
    this.showSetupStep(resolved.step);
  }
}

export function createSetupFlow(options) {
  return new SetupFlow(options);
}
