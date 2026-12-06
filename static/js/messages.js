document.querySelectorAll("[data-flash]").forEach((flash) => {
  const hide = () => {
    if (flash.classList.contains("is-leaving")) return;
    flash.classList.add("is-leaving");
    flash.addEventListener("transitionend", () => flash.remove(), { once: true });
    setTimeout(() => flash.remove(), 250);
  };
  flash.addEventListener("click", hide);
  setTimeout(hide, 2000);
});
