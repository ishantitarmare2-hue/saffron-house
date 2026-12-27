"use strict";

const rupees = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR", maximumFractionDigits: 0});
const byId = id => document.getElementById(id);

function initializeMenu() {
  const search = byId("dish-search");
  if (!search) return;
  const searchClear = byId("dish-search-clear");
  const guest = document.querySelector("[data-token]");
  const storageKey = "saffron-cart:" + guest.dataset.token;
  const basket = byId("open-basket");
  const dishDialog = byId("dish-dialog");
  const basketDialog = byId("basket-dialog");
  const orderForm = byId("basket-form");
  const size = byId("dish-size");
  const qty = byId("dish-qty");
  const mealDeal = byId("dish-deal");
  const dealPrice = Number(guest.dataset.dealPrice);
  let current;
  let editingLine;
  let category = "All";
  let mainSection = "All";
  let dessertSection = "All";
  let drinkSection = "All";
  const mainFilters = byId("main-filters");
  const dessertFilters = byId("dessert-filters");
  const drinkFilters = byId("drink-filters");
  let lines = [];
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (saved?.visit === guest.dataset.visit && Array.isArray(saved.lines) && saved.lines.length <= 30) lines = saved.lines;
  } catch {
    // The menu can still be used when browser storage is unavailable.
  }
  function save() {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify({visit: guest.dataset.visit, lines}));
    } catch {}
  }
  function filter() {
    let visible = 0;
    const diet = document.querySelector('input[name="diet"]:checked').value;
    const terms = search.value.toLowerCase().split(/[\s-]+/).filter(Boolean);
    if (searchClear) searchClear.hidden = search.value.length === 0;
    mainFilters.hidden = category !== "Mains";
    if (dessertFilters) dessertFilters.hidden = category !== "Desserts & Ice Cream";
    if (drinkFilters) drinkFilters.hidden = category !== "Drinks";
    document.querySelectorAll(".dish").forEach(dish => {
      const outsideSection =
        (category === "Mains" && mainSection !== "All" && dish.dataset.section !== mainSection) ||
        (category === "Desserts & Ice Cream" && dessertSection !== "All" && dish.dataset.section !== dessertSection) ||
        (category === "Drinks" && drinkSection !== "All" && dish.dataset.section !== drinkSection);
      dish.hidden = outsideSection || (diet !== "All dishes" && dish.dataset.diet !== diet) || (category !== "All" && dish.dataset.category !== category) || !terms.every(term => dish.dataset.search.includes(term));
      if (!dish.hidden) visible++;
    });
    document.querySelectorAll(".menu-group").forEach(group => {
      group.hidden = !group.querySelector(".dish:not([hidden])");
    });
    byId("empty-menu").hidden = visible !== 0;
  }
  document.querySelector(".diet-filter").addEventListener("change", filter);
  search.addEventListener("input", filter);
  if (searchClear) {
    searchClear.addEventListener("click", () => {
      search.value = "";
      filter();
      search.focus();
    });
  }
  filter();
  document.querySelectorAll(".chips [data-category], [data-main-filter], [data-dessert-filter], [data-drink-filter]").forEach(chip => {
    chip.addEventListener("click", () => {
      if (chip.dataset.category) category = chip.dataset.category;
      else if (chip.dataset.mainFilter) mainSection = chip.dataset.mainFilter;
      else if (chip.dataset.dessertFilter) dessertSection = chip.dataset.dessertFilter;
      else drinkSection = chip.dataset.drinkFilter;
      chip.parentElement.querySelectorAll(".chip").forEach(button => {
        button.classList.toggle("selected", button === chip);
        button.setAttribute("aria-pressed", button === chip);
      });
      filter();
    });
  });

  function portionPrice(dish = current, portion = size.value) {
    return portion === "Half" ? Math.floor(dish[4] * .75) : dish[4];
  }
  function showPrice() {
    const unit = portionPrice();
    byId("dish-unit-price").textContent = rupees.format(unit);
    const add = byId("add-dish");
    if (add) add.textContent = (editingLine ? "Save changes · " : "Add to order · ") + rupees.format((unit + (mealDeal.checked ? dealPrice : 0)) * (Number(qty.value) || 1));
  }
  const cards = [];
  document.querySelectorAll("[data-dish]").forEach(button => {
    const dish = JSON.parse(button.dataset.dish);
    const stepper = button.closest(".dish").querySelector(".dish-stepper");
    if (stepper) {
      cards.push({dish, stepper, button});
      stepper.querySelector("[data-plus]").addEventListener("click", () => changeQuantity(dish, 1));
      stepper.querySelector("[data-minus]").addEventListener("click", () => changeQuantity(dish, -1));
    }
    button.addEventListener("click", () => openDish(button, dish));
  });

  // A menu can change between visits to this page, even within one seating.
  if (basket && lines.length) {
    const menu = new Map(cards.map(({dish}) => [dish[0], dish]));
    const restored = [];
    let repriced = false;
    for (const line of lines) {
      const dish = menu.get(line?.id);
      if (!dish || line.name !== dish[1] ||
          !(dish[9] ? ["Full", "Half"] : ["Regular"]).includes(line.size) ||
          !Number.isInteger(line.qty) || line.qty < 1 || line.qty > 20 ||
          !["Mild", "Medium", "Hot"].includes(line.spice) ||
          typeof line.notes !== "string" || line.notes.length > 160 ||
          typeof line.deal !== "boolean" || (line.deal && line.id !== 1)) continue;
      const unit = portionPrice(dish, line.size) + (line.deal ? dealPrice : 0);
      if (unit !== line.unit) repriced = true;
      restored.push({...line, unit});
    }
    const removed = restored.length !== lines.length;
    if (removed || repriced) {
      lines = restored;
      save();
      const notice = document.createElement("p");
      notice.className = "panel";
      notice.setAttribute("role", "status");
      notice.textContent = [
        removed && "Some saved selections are no longer available and were removed.",
        repriced && "Prices have changed. Review your updated total before ordering."
      ].filter(Boolean).join(" ");
      search.closest(".guest-main").prepend(notice);
    }
  }

  function openDish(button, dish, line = null) {
    current = dish;
    editingLine = line;
    const photo = byId("dish-full-photo");
    photo.src = button.closest(".dish").querySelector(".dish-photo").src;
    photo.alt = current[1];
    byId("dish-title").textContent = current[1];
    byId("dish-category").textContent = current[2];
    byId("dish-description").textContent = current[3];
    byId("dish-allergens").textContent = current[5];
    byId("dish-spice").value = line?.spice ?? current[6];
    size.replaceChildren(...(current[9] ? ["Full", "Half"] : ["Regular"]).map(value => new Option(value)));
    if (line) size.value = line.size;
    mealDeal.checked = line?.deal ?? false;
    byId("dish-deal-option").hidden = current[0] !== 1;
    qty.value = line?.qty ?? 1;
    byId("dish-notes").value = line?.notes ?? "";
    showPrice();
    dishDialog.showModal();
    dishDialog.scrollTop = 0;
  }
  size.addEventListener("change", showPrice);
  mealDeal.addEventListener("change", showPrice);
  qty.addEventListener("input", showPrice);
  [dishDialog, basketDialog].forEach(dialog => {
    dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", event => {
      if (event.target === dialog) dialog.close();
    });
  });
  byId("dish-form").addEventListener("submit", event => {
    event.preventDefault();
    if (!basket || (!editingLine && lines.length >= 30)) return;
    const unit = portionPrice();
    const selection = {id: current[0], name: current[1], unit: unit + (mealDeal.checked ? dealPrice : 0), deal: mealDeal.checked, size: size.value, qty: Number(qty.value),
      spice: byId("dish-spice").value, notes: byId("dish-notes").value.trim()};
    const editedIndex = lines.indexOf(editingLine);
    if (editedIndex >= 0) lines[editedIndex] = selection;
    else lines.push(selection);
    save();
    dishDialog.close();
    renderBasket();
    if (editedIndex >= 0) byId("basket-lines").children[editedIndex].querySelector("[data-customize]").focus();
  });

  function changeQuantity(dish, difference) {
    const index = lines.findLastIndex(line => line.id === dish[0]);
    const last = lines[index];
    if (difference < 0) {
      if (!last) return;
      last.qty--;
      if (!last.qty) lines.splice(index, 1);
    } else if (last && last.qty < 20) {
      last.qty++;
    } else if (lines.length < 30) {
      // Repeat the most recent customization, or use the menu defaults for a new dish.
      lines.push(last ? {...last, qty: 1} : {
        id: dish[0], name: dish[1], unit: dish[4], size: dish[9] ? "Full" : "Regular",
        qty: 1, spice: dish[6], deal: false, notes: ""
      });
    }
    save();
    renderBasket();
  }

  function renderBasket() {
    if (!basket) return;
    const count = lines.reduce((sum, line) => sum + line.qty, 0);
    const total = rupees.format(lines.reduce((sum, line) => sum + line.unit * line.qty, 0));
    basket.disabled = count === 0;
    byId("basket-count").textContent = count + (count === 1 ? " item · " : " items · ") + total;
    for (const {dish, stepper} of cards) {
      const matches = lines.filter(line => line.id === dish[0]);
      const quantity = matches.reduce((sum, line) => sum + line.qty, 0);
      stepper.querySelector("output").textContent = quantity;
      stepper.querySelector("[data-minus]").disabled = quantity === 0;
      stepper.querySelector("[data-plus]").disabled = lines.length >= 30 && !(matches.at(-1)?.qty < 20);
    }
    const container = byId("basket-lines");
    container.replaceChildren(...lines.map((line, index) => {
      const row = byId("basket-row").content.firstElementChild.cloneNode(true);
      const card = cards.find(card => card.dish[0] === line.id);
      row.querySelector(".basket-photo").src = card.button.closest(".dish").querySelector(".dish-photo").src;
      const options = [line.size, line.spice, line.deal ? "+ Mango Lassi" : "", line.notes].filter(Boolean).join(" · ");
      const selection = line.name + ", " + options;
      row.querySelector("[data-name]").textContent = line.name;
      row.querySelector("[data-options]").textContent = options;
      row.querySelector("[data-subtotal]").textContent = rupees.format(line.unit * line.qty);
      row.querySelector("output").textContent = line.qty;
      row.querySelector(".dish-stepper").setAttribute("aria-label", "Quantity for " + selection);
      row.querySelector('[data-edit="plus"]').disabled = line.qty >= 20;
      const edit = row.querySelector("[data-customize]");
      edit.setAttribute("aria-label", "Edit " + selection);
      edit.addEventListener("click", () => {
        openDish(card.button, card.dish, line);
      });
      const actions = {minus: "Remove one ", plus: "Add one ", remove: "Remove selection "};
      for (const button of row.querySelectorAll("[data-edit]")) {
        const action = button.dataset.edit;
        button.setAttribute("aria-label", actions[action] + selection);
        button.addEventListener("click", () => {
          if (action === "remove" || (action === "minus" && line.qty === 1)) {
            lines.splice(index, 1);
          } else {
            line.qty += action === "plus" ? 1 : -1;
          }
          save();
          renderBasket();
          if (!lines.length) {
            basketDialog.close();
            search.focus();
            return;
          }
          const nextRow = container.children[Math.min(index, lines.length - 1)];
          const nextButton = nextRow.querySelector('[data-edit="' + action + '"]');
          (nextButton.disabled ? nextRow.querySelector('[data-edit="minus"]') : nextButton).focus();
        });
      }
      return row;
    }));
    byId("place-order").disabled = count === 0;
    byId("place-order").textContent = "Place order · " + total;
  }
  if (basket) basket.addEventListener("click", () => basketDialog.showModal());
  orderForm.addEventListener("submit", () => {
    byId("basket-data").value = JSON.stringify(lines);
    try {
      sessionStorage.setItem(storageKey + ":submitted", orderForm.elements.request_id.value);
    } catch {}
    byId("place-order").disabled = true;
  });
  renderBasket();
}

function clearSubmittedBasket() {
  const submitted = byId("submitted-order")?.dataset.submitted;
  if (!submitted) return;
  const key = "saffron-cart:" + document.querySelector("[data-token]").dataset.token;
  try {
    if (sessionStorage.getItem(key + ":submitted") === submitted) {
      sessionStorage.removeItem(key);
      sessionStorage.removeItem(key + ":submitted");
    }
  } catch {}
}

function initializePayment() {
  document.querySelectorAll(".payment-form").forEach(form => {
    const split = form.elements.split;
    const part = form.elements.part;
    const chosen = JSON.parse(form.dataset.paid);
    const total = Number(form.dataset.total);
    const tip = form.elements.tip;
    const method = form.elements.method;
    const quotes = JSON.parse(form.dataset.cardQuotes);
    const bill = form.closest("[data-live]");
    const savingsRow = bill.querySelector("[data-saved]");
    const tipAmount = () => Math.floor((total * Number(tip.value) + 50) / 100);
    function saving(share) {
      return method.value === "Card" ? quotes[split.value][share - 1] : 0;
    }
    function amount(share) {
      const withTip = total + tipAmount();
      return Math.floor(withTip / Number(split.value)) + (share <= withTip % Number(split.value) ? 1 : 0) - saving(share);
    }
    function showAmount() {
      const discount = part.value ? saving(Number(part.value)) : 0;
      const saved = Number(savingsRow.dataset.saved) + discount;
      savingsRow.hidden = !saved;
      bill.querySelector("[data-saved-value]").textContent = "−" + rupees.format(saved);
      bill.querySelector("[data-tip-row]").hidden = !tipAmount();
      bill.querySelector("[data-tip-percent]").textContent = tip.value;
      bill.querySelector("[data-tip-value]").textContent = rupees.format(tipAmount());
      bill.querySelector("[data-bill-total]").textContent = rupees.format(total + tipAmount() - saved);
      form.querySelector("[data-card-summary]").hidden = !discount;
      form.querySelector("[data-card-saving]").textContent = "−" + rupees.format(discount);
      form.elements.quoted_amount.value = part.value ? amount(Number(part.value)) : "";
      form.querySelector("[data-pay-amount]").textContent = part.value ? rupees.format(amount(Number(part.value))) : "";
    }
    function renderParts() {
      const previous = part.value;
      part.replaceChildren();
      for (let share = 1; share <= Number(split.value); share++) {
        if (!chosen.includes(share)) part.add(new Option("Share " + share + " · " + rupees.format(amount(share)), share));
      }
      if ([...part.options].some(option => option.value === previous)) part.value = previous;
      showAmount();
    }
    part.addEventListener("change", showAmount);
    split.addEventListener("change", renderParts);
    tip.addEventListener("change", renderParts);
    method.addEventListener("change", renderParts);
    form.addEventListener("input", () => { form.dataset.editing = "true"; });
    renderParts();
  });
  document.querySelectorAll(".quiz-form, form:has(.rating)").forEach(form =>
    form.addEventListener("input", () => { form.dataset.editing = "true"; }));
}

function renderTimers() {
  const now = Math.floor(Date.now() / 1000);
  document.querySelectorAll("[data-countdown], [data-elapsed]").forEach(node => {
    const seconds = node.dataset.countdown ? Number(node.dataset.countdown) - now : now - Number(node.dataset.elapsed);
    if (seconds < 0 && node.dataset.countdown) {
      node.textContent = "Finishing up";
      return;
    }
    const safe = Math.max(0, seconds);
    node.textContent = Math.floor(safe / 60) + ":" + String(safe % 60).padStart(2, "0");
  });
}

// Use the server's remaining lifetime so a laptop with a different clock
// still requests a fresh code. The server alone decides when to rotate.
function updateDemoTimers() {
  let due = false;
  const now = Date.now();
  for (const timer of document.querySelectorAll("[data-qr-seconds]")) {
    timer.deadline ??= now + Number(timer.dataset.qrSeconds) * 1000;
    const left = Math.ceil((timer.deadline - now) / 1000);
    if (left <= 0) {
      due = true;
      timer.textContent = "refreshing…";
    } else {
      timer.textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
    }
  }
  return due;
}

let refreshing = false;
let pollAfter = 0;
let retryDelay = 0;
async function refresh() {
  const live = document.querySelector("[data-live]");
  if (!live || refreshing || document.hidden || Date.now() < pollAfter) return;
  // Selecting a customer link normally pauses polling. At expiry the link
  // is invalid, so allow the demo floor to replace it even while focused.
  const rotate = updateDemoTimers();
  const busy = () => live.querySelector("[data-editing]") || (!rotate && live.contains(document.activeElement));
  if (busy()) return;
  refreshing = true;
  try {
    const response = await fetch(location.href, {cache: "no-store", headers: {"X-Saffron-Poll": "1"}});
    if (response.redirected && new URL(response.url).pathname === "/ops/login" &&
        document.body.classList.contains("ops-page")) {
      location.replace("/ops/login");
      return;
    }
    if (!response.ok) {
      retryDelay = Math.min(60000, Math.max(retryDelay * 2, 5000, Number(response.headers.get("Retry-After")) * 1000 || 0));
      pollAfter = Date.now() + retryDelay + Math.random() * 1500;
      return;
    }
    retryDelay = 0;
    if (response.redirected) return;
    const next = new DOMParser().parseFromString(await response.text(), "text/html").querySelector("[data-live]");
    if (next && !busy()) {
      live.replaceWith(next);
      updateDemoTimers();
      initializePayment();
      renderTimers();
    }
  } catch {
    retryDelay = Math.min(60000, retryDelay * 2 || 5000);
    pollAfter = Date.now() + retryDelay + Math.random() * 1500;
  } finally {
    refreshing = false;
  }
}

document.addEventListener("click", async event => {
  const togglePwd = event.target.closest("[data-toggle-password]");
  if (togglePwd) {
    const input = togglePwd.parentElement.querySelector("input");
    if (input) {
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      togglePwd.classList.toggle("is-visible", !showing);
      togglePwd.setAttribute("aria-label", showing ? "Show password" : "Hide password");
    }
    return;
  }

  const copy = event.target.closest("[data-copy]");
  if (copy) {
    const value = copy.dataset.copy;
    const labelTarget = copy.querySelector("span") || copy;
    const original = labelTarget.textContent;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(value);
      } else {
        const input = document.createElement("textarea");
        input.value = value;
        document.body.append(input);
        try {
          input.select();
          if (!document.execCommand("copy")) throw new Error("Copy unavailable");
        } finally {
          input.remove();
        }
      }
      labelTarget.textContent = "Copied!";
      setTimeout(() => { labelTarget.textContent = original; }, 2000);
    } catch {
      labelTarget.textContent = "Copy unavailable";
    }
  }
  const printButton = event.target.closest("[data-print-card], [data-print]");
  if (printButton) {
    clearPrintSelection();
    if (printButton.hasAttribute("data-print-card")) {
      printButton.closest(".qr-card").classList.add("print-selected");
    }
    printDocument();
  }
});

function printDocument() {
  if (navigator.userAgent.includes("SaffronHouse/1")) {
    window.prompt("saffron-print");
  } else {
    window.print();
  }
}

function clearPrintSelection() {
  document.querySelector(".qr-card.print-selected")?.classList.remove("print-selected");
}
window.addEventListener("afterprint", clearPrintSelection);

const staffMenu = document.getElementById("staff-menu-toggle");
if (staffMenu) {
  function setMenuOpen(open) {
    staffMenu.setAttribute("aria-expanded", String(open));
    staffMenu.textContent = open ? "Close" : "Menu";
  }
  staffMenu.hidden = false;
  staffMenu.addEventListener("click", () => {
    const open = staffMenu.getAttribute("aria-expanded") === "true";
    setMenuOpen(!open);
  });
  document.addEventListener("click", event => {
    if (staffMenu.getAttribute("aria-expanded") !== "true" || !staffMenu.offsetWidth) return;
    if (!event.target.closest(".sidebar") || event.target.closest("#staff-nav a, .sidebar .brand")) {
      setMenuOpen(false);
    }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && staffMenu.offsetWidth && staffMenu.getAttribute("aria-expanded") === "true") {
      setMenuOpen(false);
      staffMenu.focus();
    }
  });
}

initializeMenu();
if (document.querySelector("[data-print-on-load]")) window.addEventListener("load", printDocument, {once: true});
clearSubmittedBasket();
initializePayment();
renderTimers();
setInterval(renderTimers, 1000);
// Stagger devices that opened a menu at the same time.
setInterval(refresh, 4000 + Math.random() * 800);
if (document.querySelector("[data-qr-seconds]")) {
  updateDemoTimers();
  setInterval(() => { if (updateDemoTimers()) refresh(); }, 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
}

// Keep the email token out of HTTP request URLs and access logs.
const resetToken = document.getElementById("reset-token");
if (resetToken && location.hash) {
  resetToken.value = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
}
