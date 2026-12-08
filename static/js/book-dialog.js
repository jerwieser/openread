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

const showDialogFailure = () => {
  const body = document.getElementById("book-dialog-body");
  const dialog = document.getElementById("book-dialog");
  if (!body || !dialog) return;
  body.innerHTML = '<p class="text-center fg-2 mb-0">That didn\'t load. Try again.</p>';
  Dialog.getOrCreateInstance(dialog).show();
};

document.body.addEventListener("htmx:responseError", (event) => {
  if (event.detail.target && event.detail.target.id === "book-dialog-body") showDialogFailure();
});
document.body.addEventListener("htmx:sendError", (event) => {
  if (event.detail.target && event.detail.target.id === "book-dialog-body") showDialogFailure();
});
document.body.addEventListener("htmx:sendAbort", (event) => {
  if (!event.detail.target || event.detail.target.id !== "book-dialog-body") return;
  // A second book replaces this request and paints its own spinner. An abort
  // with nothing following it would otherwise leave that spinner up.
  setTimeout(() => {
    const body = document.getElementById("book-dialog-body");
    if (!body || !body.textContent.includes("Loading the book")) return;
    if (document.querySelector("[hx-sync='#book-dialog:replace'].htmx-request")) return;
    showDialogFailure();
  }, 0);
});
