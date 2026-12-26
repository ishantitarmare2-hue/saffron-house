"use strict";
(() => {
  function locate(status, done, finish = () => {}) {
    if (!window.isSecureContext || !navigator.geolocation) {
      status.textContent = "Open the HTTPS menu in your phone browser or update the app to use location.";
      finish();
      return;
    }
    status.textContent = "Checking precise location…";
    navigator.geolocation.getCurrentPosition(position => {
      status.textContent = "";
      finish();
      done(position);
    }, error => {
      status.textContent = error.code === 1
        ? "Allow precise location for this site or app and try again."
        : "Could not get a location. Check your phone’s location settings and retry.";
      finish();
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 15000 });
  }

  const setup = document.getElementById("locate-restaurant");
  if (setup) {
    const status = document.getElementById("position-info");
    setup.addEventListener("click", () => locate(status, ({coords}) => {
      if (coords.accuracy > 20) {
        status.textContent = "Location is too imprecise. Retry or enter the coordinates from a map pin.";
        return;
      }
      setup.form.elements.latitude.value = coords.latitude.toFixed(7);
      setup.form.elements.longitude.value = coords.longitude.toFixed(7);
      status.textContent = "Estimated accuracy ±" + Math.ceil(coords.accuracy) + " m. Check the pin before saving.";
    }));
    return;
  }

  const ready = new WeakSet();
  document.addEventListener("submit", event => {
    const form = event.target;
    if (!form.matches("form[data-location]") || ready.delete(form)) return;
    // Wait before app.js serializes the order and locks its submit button.
    event.preventDefault();
    event.stopImmediatePropagation();
    if (form.hasAttribute("aria-busy")) return;
    const button = event.submitter || form.querySelector('button[type="submit"]');
    let status = form.querySelector("[data-location-status]");
    if (!status) {
      status = document.createElement("p");
      status.dataset.locationStatus = "";
      status.setAttribute("role", "status");
      button.before(status);
    }
    form.setAttribute("aria-busy", "true");
    form.dataset.editing = "true";
    const dialog = form.closest("dialog");
    let cancelled = false;
    const cancel = () => { cancelled = true; };
    if (dialog) dialog.addEventListener("close", cancel, {once:true});
    const finish = () => {
      if (dialog) dialog.removeEventListener("close", cancel);
      form.removeAttribute("aria-busy");
      delete form.dataset.editing;
    };
    locate(status, ({coords, timestamp}) => {
      if (cancelled || !form.isConnected || button.disabled) return;
      if (coords.accuracy > 50) {
        status.textContent = "Location is too imprecise. Enable precise location and retry.";
        return;
      }
      const fields = {latitude: coords.latitude, longitude: coords.longitude,
                      accuracy: coords.accuracy, located_at: timestamp};
      for (const [name, value] of Object.entries(fields)) {
        const field = document.createElement("input");
        field.type = "hidden";
        field.name = name;
        field.value = value;
        form.append(field);
      }
      ready.add(form);
      try {
        form.requestSubmit(button);
      } finally {
        ready.delete(form);
        for (const name of Object.keys(fields)) form.elements[name].remove();
      }
    }, finish);
  }, true);
})();
