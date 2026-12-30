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
  const refine = byId("menu-refine");
  const exclusions = new Set();
  const dishCount = n => n + (n === 1 ? " dish" : " dishes");
  function conflicts(article) {
    if (!exclusions.size) return false;
    return !article || (article.dataset.allergens ?? "unknown").split(" ")
      .some(tag => tag === "unknown" || exclusions.has(tag));
  }
  function flagged(line) {
    return conflicts(articles.get(line.id)) || (line.deal && conflicts(articles.get(5)));
  }
  function normalize(value) {
    return value.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
      .replace(/\bnon[\s-]*veg(?:etarian)?\b/g, "nonveg").replace(/\bvegetarian\b/g, "veg")
      .replace(/\bbiriyani\b/g, "biryani").replace(/\bdaal\b/g, "dal")
      .replace(/[\s.,&/()'’–-]+/g, " ").trim();
  }

  function filter() {
    let visible = 0;
    const diet = document.querySelector('input[name="diet"]:checked').value;
    const terms = normalize(search.value).split(" ").filter(Boolean);
    const selected = [...refine.querySelectorAll("input:checked")];
    const heat = new Set();
    exclusions.clear();
    for (const input of selected) (input.name === "heat" ? heat : exclusions).add(input.value);
    const lassi = document.querySelector('.dish[data-key="5"]');
    const deal = document.querySelector(".dish-badge-deal");
    if (deal) deal.hidden = conflicts(lassi);
    const cover = document.querySelector(".cover-plate");
    if (cover) {
      const featured = document.querySelector('.dish[data-key="44"]');
      cover.hidden = !featured?.querySelector("[data-dish]") || conflicts(featured) ||
        (diet !== "All dishes" && featured.dataset.diet !== diet) ||
        (heat.size > 0 && !heat.has(featured.dataset.spice));
    }
    if (searchClear) searchClear.hidden = search.value.length === 0;
    mainFilters.hidden = category !== "Mains";
    if (dessertFilters) dessertFilters.hidden = category !== "Desserts & Ice Cream";
    if (drinkFilters) drinkFilters.hidden = category !== "Drinks";
    document.querySelectorAll(".dish").forEach(dish => {
      const outsideSection =
        (category === "Mains" && mainSection !== "All" && dish.dataset.section !== mainSection) ||
        (category === "Desserts & Ice Cream" && dessertSection !== "All" && dish.dataset.section !== dessertSection) ||
        (category === "Drinks" && drinkSection !== "All" && dish.dataset.section !== drinkSection);
      const text = normalize(dish.dataset.search);
      const matches = terms.every(term => {
        if (term === "veg" || term === "nonveg") return normalize(dish.dataset.diet) === term;
        if (["mild", "medium", "hot"].includes(term)) {
          return dish.dataset.spice.toLowerCase() === term ||
            (terms.length > 1 && normalize(dish.querySelector("h3").textContent).split(" ").includes(term));
        }
        return text.includes(term);
      });
      dish.hidden = outsideSection || (diet !== "All dishes" && dish.dataset.diet !== diet) ||
        (category !== "All" && dish.dataset.category !== category) || !matches ||
        (heat.size > 0 && !heat.has(dish.dataset.spice)) || conflicts(dish);
      dish.querySelector(".dish-declaration").hidden = exclusions.size === 0;
      if (!dish.hidden) visible++;
    });
    document.querySelectorAll(".menu-group").forEach(group => {
      const count = group.querySelectorAll(".dish:not([hidden])").length;
      group.hidden = !count;
      group.querySelector(".section-count").textContent = dishCount(count);
    });
    byId("empty-menu").hidden = visible !== 0;
    byId("dish-count").textContent = dishCount(visible);
    byId("show-dishes").textContent = visible ? "Show " + dishCount(visible) : "No matches";
    byId("filter-count").hidden = !selected.length;
    byId("filter-count").textContent = selected.length;
    document.querySelector(".refine-results [data-reset-menu]").hidden =
      !selected.length && !search.value && diet === "All dishes" && category === "All";
    const applied = byId("applied-filters");
    applied.hidden = !selected.length || refine.open;
    applied.replaceChildren(...selected.map(input => {
      const chip = document.createElement("button");
      chip.type = "button";
      const label = (input.name === "exclude" ? "Exclude " : "") + input.parentElement.textContent.trim();
      chip.textContent = label + " ×";
      chip.setAttribute("aria-label", "Remove filter " + label);
      chip.onclick = () => {
        input.checked = false;
        filter();
        refine.querySelector("summary").focus({preventScroll: true});
      };
      return chip;
    }));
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
  refine.addEventListener("toggle", () => {
    byId("applied-filters").hidden = refine.open || !refine.querySelector(":checked");
  });
  refine.addEventListener("change", filter);
  byId("show-dishes").addEventListener("click", () => {
    refine.open = false;
    refine.querySelector("summary").focus();
  });
  document.querySelectorAll("[data-reset-menu]").forEach(button => button.addEventListener("click", () => {
    search.value = "";
    document.querySelector('[name="diet"][value="All dishes"]').checked = true;
    refine.querySelectorAll("input").forEach(input => input.checked = false);
    refine.open = false;
    category = mainSection = drinkSection = dessertSection = "All";
    document.querySelectorAll(".menu-controls .chips").forEach(tray => {
      tray.querySelectorAll(".chip").forEach((chip, index) => {
        chip.classList.toggle("selected", index === 0);
        chip.setAttribute("aria-pressed", index === 0);
      });
      tray.scrollLeft = 0;
    });
    filter();
    search.focus();
  }));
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
  let busy = false;
  let expired = false;
  let disconnected = false;
  const cards = [];
  const articles = new Map();
  function bindCards() {
    cards.length = 0;
    articles.clear();
    document.querySelectorAll(".dish[data-key]").forEach(node => articles.set(Number(node.dataset.key), node));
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

  }
  bindCards();
  const findCard = id => cards.find(card => card.dish[0] === id);
  function revision(id) {
    return Number(articles.get(id)?.dataset.revision);
  }
  function updateNotice() {
    const message = expired ? "Table access changed. Reopen this menu to continue." :
      disconnected ? "Could not refresh availability. Retrying automatically." :
      lines.some(line => line.blocked) ? "Unavailable selections are excluded from the total. Remove them or wait for availability." :
      lines.some(line => line.review) ? "Your selection changed. Check the details and total before confirming." : "";
    document.querySelectorAll(".sync-message").forEach(node => {
      node.hidden = !message;
      node.textContent = message;
    });
  }

  function reconcile() {
    if (!basket) return;
    for (const line of lines) {
      const dish = findCard(line.id)?.dish;
      line.blocked = !dish ? (articles.has(line.id) ? "Sold out" : "Off menu") :
        dish[1] !== line.name ? "Dish changed" :
        !(dish[9] ? ["Full", "Half"] : ["Regular"]).includes(line.size) ? "Portion unavailable" : "";
      if (line.blocked) continue;
      if (line.deal && guest.dataset.deal !== "1") {
        line.deal = false;
        line.review = "Mango Lassi unavailable · add-on removed";
      }
      const unit = portionPrice(dish, line.size) + (line.deal ? dealPrice : 0);
      if (!line.review && (line.unit !== unit ||
          (line.deal && line.lassi !== Number(guest.dataset.lassi)) ||
          (line.revision !== undefined && line.revision !== revision(line.id)))) {
        line.review = line.unit !== unit ? "Price changed from " + rupees.format(line.unit) + " each" : "Dish updated · check ingredients";
      }
      Object.assign(line, {unit, revision: revision(line.id), lassi: Number(guest.dataset.lassi)});
    }
    save();
  }
  lines = basket ? lines.filter(line => Number.isInteger(line?.id) && typeof line.name === "string" &&
    ["Regular", "Half", "Full"].includes(line.size) && Number.isInteger(line.unit) &&
    Number.isInteger(line.qty) && line.qty >= 1 && line.qty <= 20 &&
    ["Mild", "Medium", "Hot"].includes(line.spice) && typeof line.notes === "string" &&
    line.notes.length <= 160 && typeof line.deal === "boolean" && (!line.deal || line.id === 1)) : [];
  reconcile();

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
    byId("dish-deal-option").hidden = current[0] !== 1 || guest.dataset.deal !== "1" || (!mealDeal.checked && conflicts(articles.get(5)));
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
      if (!busy && event.target === dialog) dialog.close();
    });
  });
  byId("dish-form").addEventListener("submit", event => {
    event.preventDefault();
    if (expired || byId("add-dish")?.disabled || !basket || (!editingLine && lines.length >= 30)) return;
    const unit = portionPrice();
    const selection = {id: current[0], revision: revision(current[0]), lassi: Number(guest.dataset.lassi), name: current[1], unit: unit + (mealDeal.checked ? dealPrice : 0), deal: mealDeal.checked, size: size.value, qty: Number(qty.value),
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
    const index = lines.findLastIndex(line => line.id === dish[0] && !line.blocked);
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
        id: dish[0], revision: revision(dish[0]), lassi: Number(guest.dataset.lassi), name: dish[1], unit: dish[4], size: dish[9] ? "Full" : "Regular",
        qty: 1, spice: dish[6], deal: false, notes: ""
      });
    }
    save();
    renderBasket();
  }

  function renderBasket() {
    if (!basket) return;
    updateNotice();
    const valid = lines.filter(line => !line.blocked);
    const blocked = valid.length !== lines.length;
    const count = valid.reduce((sum, line) => sum + line.qty, 0);
    const total = rupees.format(valid.reduce((sum, line) => sum + line.unit * line.qty, 0));
    basket.disabled = !lines.length || busy;
    byId("basket-count").textContent = (blocked ? "Review · " : "") + count + (count === 1 ? " item · " : " items · ") + total;
    for (const {dish, stepper} of cards) {
      const matches = lines.filter(line => line.id === dish[0] && !line.blocked);
      const quantity = matches.reduce((sum, line) => sum + line.qty, 0);
      stepper.querySelector("output").textContent = quantity;
      stepper.querySelector("[data-minus]").disabled = quantity === 0;
      stepper.querySelector("[data-plus]").disabled = lines.length >= 30 && !(matches.at(-1)?.qty < 20);
    }
    byId("basket-allergy").hidden = !lines.some(flagged);
    const container = byId("basket-lines");
    container.replaceChildren(...lines.map((line, index) => {
      const row = byId("basket-row").content.firstElementChild.cloneNode(true);
      const card = cards.find(card => card.dish[0] === line.id);
      const photo = articles.get(line.id)?.querySelector(".dish-photo");
      if (photo) row.querySelector(".basket-photo").src = photo.src;
      else row.querySelector(".basket-photo").hidden = true;
      if (line.blocked || line.review) {
        const flag = document.createElement("strong");
        flag.className = "cart-warning";
        flag.textContent = line.blocked || line.review;
        row.querySelector(".basket-copy").append(flag);
      }
      if (flagged(line)) {
        const warning = document.createElement("strong");
        warning.className = "cart-warning";
        warning.textContent = "Check allergens with staff";
        row.querySelector(".basket-copy").append(warning);
      }
      const options = [line.size, line.spice, line.deal ? "+ Mango Lassi" : "", line.notes].filter(Boolean).join(" · ");
      const selection = line.name + ", " + options;
      row.querySelector("[data-name]").textContent = line.name;
      row.querySelector("[data-options]").textContent = options;
      row.querySelector("[data-subtotal]").textContent = line.blocked ? "Excluded" : rupees.format(line.unit * line.qty);
      row.querySelector("output").textContent = line.qty;
      row.querySelector(".dish-stepper").setAttribute("aria-label", "Quantity for " + selection);
      row.querySelector('[data-edit="plus"]').disabled = line.qty >= 20;
      const edit = row.querySelector("[data-customize]");
      if (line.blocked) {
        edit.disabled = true;
        row.querySelectorAll(".dish-stepper button").forEach(button => button.disabled = true);
      }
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
    byId("place-order").disabled = expired || busy || blocked || count === 0;
    byId("place-order").textContent = (lines.some(line => line.review) ? "Confirm changes · " : "Place order · ") + total;
  }

  function applyMenu(data) {
    const template = document.createElement("template");
    // This fragment comes from the same autoescaped Jinja template as the initial page.
    template.innerHTML = data.cards;
    byId("menu-cards").replaceChildren(template.content);
    guest.dataset.version = data.version;
    guest.dataset.deal = data.deal ? "1" : "0";
    guest.dataset.lassi = data.lassi;
    byId("deal-allergens").textContent = data.allergens;
    bindCards();
    filter();
    reconcile();
    renderBasket();
    const cover = document.querySelector(".cover-plate");
    const featured = articles.get(44);
    if (cover && featured?.querySelector("[data-dish]")) {
      cover.querySelector("img").src = featured.querySelector("img").src;
      cover.querySelector("figcaption").textContent = featured.querySelector("h3").textContent;
    }
    if (dishDialog.open) {
      const fresh = findCard(current[0]);
      if (!fresh || JSON.stringify(fresh.dish) !== JSON.stringify(current) ||
          (mealDeal.checked && !data.deal)) {
        dishDialog.close();
        const node = (basketDialog.open ? basketDialog : guest).querySelector(".sync-message");
        node.hidden = false;
        node.textContent = current[1] + " changed. Please review the menu and select again.";
      } else {
        byId("dish-deal-option").hidden = current[0] !== 1 || !data.deal || (!mealDeal.checked && conflicts(articles.get(5)));
      }
    }
  }

  let timer, syncing = false, delay = 12000;
  function schedule() {
    clearTimeout(timer);
    if (!document.hidden && !expired) timer = setTimeout(sync, delay + Math.random() * 2000);
  }
  async function sync() {
    if (syncing || document.hidden || expired || busy) return;
    syncing = true;
    const url = new URL(location.pathname, location.origin);
    url.search = new URLSearchParams({menu_since: guest.dataset.version, seat: guest.dataset.visit, access: guest.dataset.access});
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch(url, {cache: "no-store", signal: controller.signal});
      const data = response.status === 200 ? await response.json() : null;
      if (busy) return;
      if (response.ok) updateOrderCount(response.headers.get("X-Active-Orders"));
      const reconnect = disconnected;
      disconnected = false;
      if (response.status === 409 || response.status === 403) {
        expired = true;
        if (byId("add-dish")) byId("add-dish").disabled = true;
        byId("place-order").disabled = true;
        updateNotice();
      } else if (!response.ok) throw Error();
      else if (data) applyMenu(data);
      else if (reconnect) updateNotice();
      delay = 12000;
    } catch {
      disconnected = true;
      updateNotice();
      delay = Math.min(delay * 2, 60000);
    } finally {
      clearTimeout(timeout);
      syncing = false;
      schedule();
    }
  }
  document.addEventListener("visibilitychange", () => document.hidden ? clearTimeout(timer) : sync());
  window.addEventListener("online", sync);
  window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
  schedule();
  if (basket) basket.addEventListener("click", () => {
    renderBasket();
    basketDialog.showModal();
    sync();
  });
  orderForm.addEventListener("submit", async event => {
    event.preventDefault();
    const place = byId("place-order");
    if (!basket || place.disabled || busy || expired) return;
    const error = byId("order-error");
    error.hidden = true;
    if (lines.some(line => line.review)) {
      lines.forEach(line => delete line.review);
      save();
      renderBasket();
      return;
    }
    byId("basket-data").value = JSON.stringify(lines);
    const body = new URLSearchParams(new FormData(orderForm));
    busy = true;
    orderForm.inert = true;
    place.disabled = true;
    place.textContent = "Placing order…";
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 20000);
    try {
      const result = await fetch(orderForm.action, {method: "POST", body,
        headers: {Accept: "application/json"}, signal: controller.signal});
      if (result.ok) {
        const {next} = await result.json();
        if (!next?.startsWith(location.pathname + "?")) throw Error();
        try { sessionStorage.setItem(storageKey + ":submitted", orderForm.elements.request_id.value); } catch {}
        location.assign(next);
        return;
      }
      error.textContent = result.status === 409 ? "Menu or table changed. Review your order before retrying." :
        result.status === 429 ? "Please wait a minute before retrying." :
        result.status === 403 ? "Reopen the menu and check your table access." :
        "Could not place the order. Check your details or reload the menu.";
    } catch {
      error.textContent = "Order not confirmed. Check Orders before retrying. Your selections are saved here.";
    } finally {
      clearTimeout(timeout);
    }
    busy = false;
    orderForm.inert = false;
    error.hidden = false;
    error.scrollIntoView({block: "nearest"});
    renderBasket();
    sync();
  });
  basketDialog.addEventListener("cancel", event => { if (busy) event.preventDefault(); });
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

function updateOrderCount(count) {
  const icon = document.querySelector('.guest-nav a[href*="view=orders"] .nav-icon-wrap');
  if (!icon || count === null) return;
  let badge = icon.querySelector(".nav-badge");
  if (!Number(count)) {
    badge?.remove();
    return;
  }
  if (!badge) {
    badge = document.createElement("span");
    badge.className = "nav-badge";
    icon.append(badge);
  }
  badge.textContent = count;
  badge.setAttribute("aria-label", count + " active");
}

let refreshing = false;
let pollAfter = 0;
let retryDelay = 0;
function reportSync(stale) {
  const label = document.querySelector("[data-sync-label]");
  if (!label || stale === label.classList.contains("sync-stale")) return;
  label.classList.toggle("sync-stale", stale);
  label.lastChild.textContent = stale ? " Updates paused · retrying" : " Live updates";
}

async function refresh() {
  const live = document.querySelector("[data-live]");
  if (!live || refreshing || document.hidden || Date.now() < pollAfter) return;
  const version = live.dataset.orderVersion;
  const busy = () => live.querySelector("[data-editing]") ||
    (!version && live.contains(document.activeElement));
  if (busy()) return;
  refreshing = true;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 12000);
  const headers = {"X-Saffron-Poll": "1"};
  if (version) headers["X-Order-Version"] = version;
  let retry = 0;
  try {
    const response = await fetch(location.href, {cache: "no-store", headers, signal: controller.signal});
    if (response.redirected && new URL(response.url).pathname === "/ops/login" &&
        document.body.classList.contains("ops-page")) {
      location.replace("/ops/login");
      return;
    }
    if (!response.ok || response.redirected) {
      retry = Number(response.headers.get("Retry-After")) * 1000 || 0;
      throw Error();
    }
    if (response.status !== 204) {
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const next = page.querySelector("[data-live]");
      if (document.querySelector(".guest-nav") && (!page.querySelector(".guest-nav") ||
          live.dataset.visitId !== next?.dataset.visitId)) {
        location.replace(location.pathname);
        return;
      }
      if (!next) throw Error();
      const count = page.querySelector('.guest-nav a[href*="view=orders"] .nav-badge');
      updateOrderCount(count?.textContent || 0);
      if (!busy()) {
        // A focused button must not freeze the board or move focus to a different action.
        const form = document.activeElement.closest("form");
        const target = version && form && live.contains(form) && [...next.querySelectorAll("form")].find(candidate =>
          candidate.getAttribute("action") === form.getAttribute("action") &&
          candidate.elements.station?.value === form.elements.station?.value &&
          candidate.elements.current?.value === form.elements.current?.value);
        live.replaceWith(next);
        if (target) target.querySelector("button")?.focus({preventScroll: true});
        initializePayment();
        renderTimers();
      }
    }
    retryDelay = 0;
    reportSync(false);
  } catch {
    reportSync(true);
    retryDelay = Math.min(60000, Math.max(5000, retryDelay * 2, retry));
    pollAfter = Date.now() + retryDelay + Math.random() * 1500;
  } finally {
    clearTimeout(timeout);
    refreshing = false;
  }
}

function resumeUpdates() {
  pollAfter = 0;
  refresh();
}
window.addEventListener("online", resumeUpdates);
window.addEventListener("pageshow", event => { if (event.persisted) resumeUpdates(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) resumeUpdates(); });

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

function initializeTableCards() {
  const cards = [...document.querySelectorAll(".qr-card")];
  if (!cards.length) return;
  const printAll = document.querySelector("[data-print]");
  function checkImages() {
    let printable = true;
    for (const card of cards) {
      const images = [...card.querySelectorAll(".qr-frame img")];
      const failed = images.some(image => image.complete && !image.naturalWidth);
      const loading = images.some(image => !image.complete);
      const button = card.querySelector("[data-print-card]");
      button.disabled = failed || loading;
      button.querySelector("span").textContent = loading ? "Loading…" : "Print card";
      card.querySelector(".qr-feedback").hidden = !failed;
      if (button.disabled) printable = false;
    }
    printAll.disabled = !printable;
  }
  for (const card of cards) {
    const images = card.querySelectorAll(".qr-frame img");
    for (const image of images) {
      image.addEventListener("load", checkImages);
      image.addEventListener("error", checkImages);
    }
    card.querySelector("[data-retry-qr]").addEventListener("click", () => {
      for (const image of images) {
        if (image.complete && !image.naturalWidth) {
          const url = new URL(image.src);
          url.searchParams.set("retry", Date.now());
          image.src = url.href;
        }
      }
      checkImages();
    });
  }
  checkImages();
}

initializeTableCards();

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

// Keep the email token out of HTTP request URLs and access logs.
const resetToken = document.getElementById("reset-token");
if (resetToken && location.hash) {
  resetToken.value = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
}
