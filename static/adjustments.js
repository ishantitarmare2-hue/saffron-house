document.addEventListener("submit", event => {
  const form = event.target;
  if (!form.closest(".adjustments")) return;
  if (form.hasAttribute("aria-busy")) return event.preventDefault();
  form.setAttribute("aria-busy", "true");
  if (event.submitter) event.submitter.textContent = "Saving…";
});
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});
