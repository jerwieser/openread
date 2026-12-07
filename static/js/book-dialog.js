import { Dialog } from "../vendor/bootstrap.bundle.min.js";

document.body.addEventListener("htmx:afterSwap", (event) => {
  if (!event.detail.target || event.detail.target.id !== "book-dialog-body") return;
  const dialog = document.getElementById("book-dialog");
  if (!dialog) return;
  const heading = event.detail.target.querySelector("h2");
  const title = document.getElementById("book-dialog-title");
  if (heading && title) title.textContent = heading.textContent;
  Dialog.getOrCreateInstance(dialog).show();
});
