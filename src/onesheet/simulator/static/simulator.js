/* Start a scenario on the real simulator service. */

const status = document.querySelector(".status");
const FAILED = "Could not start the scenario.";

async function startScenario(button) {
  button.disabled = true;
  try {
    const response = await fetch("/simulator/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario: button.dataset.scenario }),
    });
    if (!response.ok) throw new Error(FAILED);
    status.textContent = `Playing: ${button.textContent}`;
  } catch {
    status.textContent = FAILED;
  } finally {
    button.disabled = false;
  }
}

for (const button of document.querySelectorAll("[data-scenario]")) {
  button.addEventListener("click", () => startScenario(button));
}
