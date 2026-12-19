/* Start a scenario or change the network on the real simulator service. */

const status = document.querySelector(".status");
const FAILED = "Could not start the scenario.";
const NETWORK_FAILED = "Could not change the network.";

async function send(button, url, body, success, failure) {
  button.disabled = true;
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(failure);
    status.textContent = success;
  } catch {
    status.textContent = failure;
  } finally {
    button.disabled = false;
  }
}

function startScenario(button) {
  return send(
    button,
    "/simulator/start",
    { scenario: button.dataset.scenario },
    `Playing: ${button.textContent}`,
    FAILED,
  );
}

function changeNetwork(button) {
  return send(
    button,
    "/simulator/network",
    { online: button.dataset.network === "true" },
    button.textContent,
    NETWORK_FAILED,
  );
}

for (const button of document.querySelectorAll("[data-scenario]")) {
  button.addEventListener("click", () => startScenario(button));
}

for (const button of document.querySelectorAll("[data-network]")) {
  button.addEventListener("click", () => changeNetwork(button));
}
