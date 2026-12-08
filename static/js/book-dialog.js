import { Dialog } from "../vendor/bootstrap.bundle.min.js";

document.body.addEventListener("click", (event) => {
  const source = event.target instanceof Element ? event.target : null;
  const link = source && source.closest("[hx-target='#book-dialog-body']");
  if (!link) return;
  const dialog = document.getElementById("book-dialog");
  const body = document.getElementById("book-dialog-body");
  const title = document.getElementById("book-dialog-title");
  if (!dialog || !body) return;
  if (title) title.textContent = "Book";
  body.innerHTML =
    '<div class="d-flex justify-content-center py-5"><span class="spinner-border" role="status"><span class="visually-hidden">Loading the book</span></span></div>';
  Dialog.getOrCreateInstance(dialog).show();
});

document.body.addEventListener("htmx:afterSwap", (event) => {
  if (!event.detail.target || event.detail.target.id !== "book-dialog-body") return;
  const dialog = document.getElementById("book-dialog");
  if (!dialog) return;
  const heading = event.detail.target.querySelector("h2");
  const title = document.getElementById("book-dialog-title");
  if (heading && title) title.textContent = heading.textContent;
  Dialog.getOrCreateInstance(dialog).show();
});
