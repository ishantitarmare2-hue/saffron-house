"use strict";

(() => {
  const filters = document.querySelector(".report-filter");
  const update = filters.querySelector("button");
  const download = document.getElementById("export-sales");
  filters.addEventListener("submit", () => {
    update.disabled = true;
    update.textContent = "Updating…";
  });
  window.addEventListener("pageshow", () => {
    update.disabled = false;
    update.textContent = "Update report";
  });

  // Download the applied range. Show failures without leaving the dashboard.
  download.form.addEventListener("submit", async event => {
    event.preventDefault();
    const notice = document.getElementById("export-error");
    notice.hidden = true;
    download.disabled = true;
    download.textContent = "Preparing…";
    try {
      const response = await fetch(download.form.action, {
        method: "POST", body: new URLSearchParams(new FormData(download.form))
      });
      if (!response.ok || !response.headers.get("Content-Type")?.includes("spreadsheetml")) throw Error();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await response.blob());
      link.download = response.headers.get("Content-Disposition")?.match(/Saffron-House-Sales-[\w-]+\.xlsx/)?.[0] || "Sales.xlsx";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    } catch {
      notice.hidden = false;
    } finally {
      download.disabled = false;
      download.textContent = "Export Excel";
    }
  });

  const select = document.getElementById("chart-method");
  if (!select) return;
  const bars = [...document.querySelectorAll("[data-point]")];
  const methods = document.querySelectorAll("[data-method]");
  const points = bars.map(button => JSON.parse(button.dataset.point));
  const money = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR", maximumFractionDigits: 0});
  const output = document.getElementById("plot-value");
  function inspect(i) {
    bars.forEach((bar, j) => {
      bar.setAttribute("aria-pressed", i === j);
      bar.tabIndex = i === j ? 0 : -1;
    });
    output.textContent = bars[i].getAttribute("aria-label");
  }
  function draw() {
    const values = points.map(p => select.value ? p.methods[select.value] : p.amount);
    const high = Math.max(...values);
    bars.forEach((bar, i) => {
      const height = values[i] / (high || 1) * 100;
      const rect = bar.querySelector("rect");
      rect.setAttribute("height", height);
      rect.setAttribute("y", 100 - height);
      bar.setAttribute("aria-label", points[i].label + " · " + money.format(values[i]));
    });
    methods.forEach(button => button.setAttribute("aria-pressed", select.value === button.dataset.method));
    inspect(values.indexOf(high));
  }
  bars.forEach((bar, i) => {
    for (const event of ["focus", "click", "pointerenter"]) bar.addEventListener(event, () => inspect(i));
    bar.addEventListener("keydown", event => {
      const next = {ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: bars.length - 1}[event.key];
      if (Number.isInteger(next)) {
        event.preventDefault();
        bars[next]?.focus();
      }
    });
  });
  methods.forEach(button => button.addEventListener("click", () => {
    select.value = select.value === button.dataset.method ? "" : button.dataset.method;
    draw();
    if (matchMedia("(max-width: 780px)").matches) select.scrollIntoView({block: "center"});
  }));
  select.addEventListener("change", draw);
  draw();
})();
