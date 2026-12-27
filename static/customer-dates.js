(() => {
  const form = document.getElementById("customer-filters");
  const {period, start, end} = form.elements;
  function updateDates() {
    const custom = period.value === "custom";
    document.getElementById("custom-dates").hidden = !custom;
    start.disabled = end.disabled = !custom;
    start.required = end.required = custom;
    end.min = start.value || start.min;
  }
  period.addEventListener("change", updateDates);
  start.addEventListener("input", updateDates);
  window.addEventListener("pageshow", updateDates);
  updateDates();
})();
