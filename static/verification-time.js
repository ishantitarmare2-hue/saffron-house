(() => {
  const timer = document.getElementById("verification-time");
  // Use server-provided time left, independent of the phone's time zone and clock offset.
  const navigation = performance.getEntriesByType("navigation")[0];
  const transit = navigation?.responseStart ? performance.now() - navigation.responseStart : 0;
  const deadline = Date.now() + Number(timer.dataset.seconds) * 1000 - transit;
  const pad = value => String(value).padStart(2, "0");
  let timeout;
  function update() {
    clearTimeout(timeout);
    const ms = deadline - Date.now();
    if (ms <= 0) {
      const badge = document.getElementById("staff-verification");
      if (badge) {
        badge.querySelector("span").textContent = "Email code at next sign-in";
        return;
      }
      document.getElementById("verification-window").hidden = true;
      document.getElementById("forget-browser").hidden = true;
      document.getElementById("verification-message").textContent =
        "Email verification expired. Enter your staff password to receive a new code.";
      document.getElementById("login-action").textContent = "Send email code";
      return;
    }
    const seconds = Math.ceil(ms / 1000);
    timer.textContent = pad(Math.floor(seconds / 3600)) + "h " +
      pad(Math.floor(seconds / 60) % 60) + "m " + pad(seconds % 60) + "s";
    if (!document.hidden) timeout = setTimeout(update, ms % 1000 || 1000);
  }
  document.addEventListener("visibilitychange", update);
  window.addEventListener("pageshow", update);
  update();
})();
