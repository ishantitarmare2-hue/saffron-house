"use strict";
(() => {
  const el = id => document.getElementById(id);
  const dialog = el("dish-editor"), form = dialog.querySelector("form"), fields = form.elements;
  const preview = el("photo-preview"), photo = fields.photo;
  const filters = ["dish-query","section-filter","stock-filter"].map(el);
  const rows = Array.from(document.querySelectorAll(".catalog-row"), row => {
    const item = JSON.parse(row.dataset.item);
    row.querySelector("[data-edit]")?.addEventListener("click", () => open(row, item));
    row.querySelector("form").addEventListener("submit", event => {
      if (event.submitter?.value === "delete" &&
          !confirm("Delete " + item[0] + " from the menu? Existing orders stay intact. You can restore it under Deleted.")) {
        event.preventDefault();
        return;
      }
      remember();
    });
    return {row, name:item[0].toLowerCase(), section:item[10] || item[1]};
  });
  function filter() {
    const [q, group, stock] = filters.map(field => field.value);
    let count = 0;
    for (const {row, name, section} of rows) {
      row.hidden = !name.includes(q.trim().toLowerCase()) || (group && section !== group) ||
        (stock ? row.dataset.state !== stock : row.dataset.state === "deleted");
      if (!row.hidden) count++;
    }
    el("match-count").textContent = count + (count === 1 ? " dish" : " dishes");
    el("no-matches").hidden = !!count;
  }
  function remember() {
    try { sessionStorage.setItem("menu-filters", JSON.stringify(filters.map(field => field.value))); } catch {}
  }
  try {
    const last = JSON.parse(sessionStorage.getItem("menu-filters"));
    sessionStorage.removeItem("menu-filters");
    if (last) filters.forEach((field,i) => field.value = last[i]);
  } catch {}
  filters.forEach(field => field.addEventListener("input", filter));
  filter();

  function open(row, item) {
    form.reset();
    el("editor-error").hidden = true;
    el("editor-title").textContent = row ? "Edit dish" : "Add dish";
    fields.id.value = row?.querySelector("[name=id]").value || "0";
    fields.revision.value = row?.querySelector("[name=revision]").value || "0";
    photo.required = !row;
    preview.hidden = !row;
    preview.removeAttribute("src");
    if (item) {
      preview.src = row.querySelector("img").src;
      for (const [key,i] of Object.entries({name:0,description:2,price:3,allergens:4,spice:5,station:6,diet:9})) {
        fields[key].value = item[i];
      }
      fields.section.value = item[10] || item[1];
      fields.portions.checked = item[8];
      fields.sold.checked = row.dataset.state === "sold";
    }
    dialog.showModal();
    dialog.scrollTop = 0;
  }
  el("new-dish").onclick = () => open();
  el("cancel-edit").onclick = () => dialog.close();
  photo.onchange = async () => {
    const file = photo.files[0];
    if (!file) return;
    const error = el("editor-error");
    error.hidden = true;
    el("save-dish").disabled = true;
    try {
      if (!["image/jpeg","image/png","image/webp"].includes(file.type) || file.size > 20*1024*1024) throw Error();
      const image = await createImageBitmap(file);
      if (image.width * image.height > 20000000) { image.close(); throw Error(); }
      const scale = Math.min(1,1200 / Math.max(image.width,image.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(image.width*scale));
      canvas.height = Math.max(1, Math.round(image.height*scale));
      canvas.getContext("2d").drawImage(image,0,0,canvas.width,canvas.height);
      image.close();
      if (photo.files[0] !== file) return;
      preview.src = canvas.toDataURL("image/jpeg",.88);
      preview.hidden = false;
      if (file.size > 4*1024*1024 || scale < 1) {
        const blob = await new Promise(resolve => canvas.toBlob(resolve,"image/jpeg",.9));
        if (photo.files[0] !== file) return;
        const transfer = new DataTransfer();
        transfer.items.add(new File([blob],"dish.jpg",{type:"image/jpeg"}));
        photo.files = transfer.files;
      }
    } catch {
      photo.value = "";
      error.textContent = "Choose a JPEG, PNG or WebP up to 20 MP and 20 MB.";
      error.hidden = false;
    } finally {
      el("save-dish").disabled = false;
    }
  };
  form.onsubmit = () => { el("save-dish").disabled = true; };
})();
