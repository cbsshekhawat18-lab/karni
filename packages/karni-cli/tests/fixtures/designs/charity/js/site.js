// Menu toggle and copy buttons.
document.querySelectorAll(".menu-toggle").forEach((button) => {
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!open));
    document.getElementById("site-nav")?.classList.toggle("is-open", !open);
  });
});
document.querySelectorAll(".copy-btn").forEach((button) => {
  button.addEventListener("click", () => navigator.clipboard?.writeText(button.dataset.copy || ""));
});
