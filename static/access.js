(() => {
  // Use a monotonic clock. Expiration is enforced separately by the server.
  function renderCodes() {
    for (const clock of document.querySelectorAll("[data-code-seconds]")) {
      if (!clock.dataset.until) clock.dataset.until = performance.now() + Number(clock.dataset.codeSeconds) * 1000;
      const seconds = Math.max(0, Math.ceil((Number(clock.dataset.until) - performance.now()) / 1000));
      clock.textContent = Math.floor(seconds/60) + ":" + String(seconds % 60).padStart(2,"0");
      if (!seconds) {
        const code = clock.closest(".stack")?.querySelector("[data-table-code]");
        if (code) code.textContent = "Expired";
      }
    }
  }
  if (document.querySelector(".floor-map")) {
    renderCodes();
    setInterval(renderCodes, 1000);
  }
  document.addEventListener("submit", event => {
    const form = event.target;
    if (!form.matches(".login-card form, .staff-accounts form, #check-in form, .table-spot form")) return;
    if (form.getAttribute("aria-busy") === "true") {
      event.preventDefault();
      return;
    }
    if (event.defaultPrevented || !event.submitter) return;
    form.setAttribute("aria-busy","true");
    // Disabling the submitter here would omit its name/value from POST.
    const button = event.submitter;
    button.dataset.original = button.textContent;
    button.textContent = "Please wait…";
  });
  window.addEventListener("pageshow", () => {
    document.querySelectorAll('form[aria-busy="true"] [data-original]').forEach(button => {
      button.textContent = button.dataset.original;
      button.form.removeAttribute("aria-busy");
    });
  });
})();
