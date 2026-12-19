// Leave the dashboard usable during a cold start of the embedding model.
(() => {
  const panel = document.querySelector("[data-cm-recommendations]");
  if (!panel || !window.fetch) return;
  const refresh = async () => {
    panel.setAttribute("aria-busy", "true");
    panel.textContent = "Checking for opportunities…";
    try {
      const response = await fetch(panel.dataset.cmRecommendations, {
        credentials: "same-origin", mode: "same-origin", redirect: "error", cache: "no-store"
      });
      if (!response.ok) throw new Error("Summary unavailable");
      // The same-origin Django fragment uses automatic escaping on all notice fields.
      const html = new DOMParser().parseFromString(await response.text(), "text/html");
      const summary = html.querySelector("[data-cm-results]");
      if (!summary) throw new Error("Unexpected response");
      panel.replaceChildren(summary);
    } catch {
      panel.textContent = "Open your recommendations to try again.";
    } finally {
      panel.removeAttribute("aria-busy");
    }
  };
  refresh();
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
})();
