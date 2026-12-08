// A button that sends a request shows a spinner and won't take a second click until the
// answer is back. A normal form keeps the spinner until the next page. A request the page
// stays for (htmx) lets the button go again when the answer arrives.
// A fast answer would clear the spinner before it reads as feedback, so hold it briefly.
const HOLD_MS = 400;
const startedAt = new WeakMap();

const arm = (button) => {
  if (!button || button.dataset.busy === "1") return;
  button.dataset.busy = "1";
  button.dataset.busyAt = String(Date.now());
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  const spinner = document.createElement("span");
  spinner.className = "spinner-border spinner-sm me-2";
  spinner.setAttribute("aria-hidden", "true");
  button.prepend(spinner);
};

const release = (button) => {
  const started = Number(button.dataset.busyAt || 0);
  const wait = Math.max(0, HOLD_MS - (Date.now() - started));
  const finish = () => {
    if (Number(button.dataset.busyAt || 0) !== started) return;
    button.disabled = false;
    button.dataset.busy = "";
    delete button.dataset.busyAt;
    button.removeAttribute("aria-busy");
    button.querySelector(".spinner-border")?.remove();
  };
  if (wait === 0) finish();
  else window.setTimeout(finish, wait);
};

let pending = null;

document.addEventListener("submit", (event) => {
  const button = event.submitter;
  if (!(button instanceof HTMLButtonElement)) return;
  const form = event.target;
  const stayed = ["hx-post", "hx-get", "hx-put", "hx-delete", "hx-patch"].some((name) => form.hasAttribute(name));
  if (stayed) {
    pending = button;
    return;
  }
  requestAnimationFrame(() => arm(button));
});

document.body.addEventListener("htmx:beforeRequest", (event) => {
  const source = event.detail.elt;
  let button = pending;
  pending = null;
  if (!(button instanceof HTMLButtonElement)) {
    if (source instanceof HTMLButtonElement) button = source;
    else if (source instanceof HTMLFormElement) button = source.querySelector("button");
    else button = null;
  }
  if (button instanceof HTMLButtonElement) {
    arm(button);
    if (event.detail.xhr) startedAt.set(event.detail.xhr, { at: Date.now(), source: event.detail.elt });
  }
});

// Keep the old button, spinner included, until the hold has elapsed.
document.body.addEventListener("htmx:beforeSwap", (event) => {
  const hold = startedAt.get(event.detail.xhr);
  if (!hold) return;
  const wait = HOLD_MS - (Date.now() - hold.at);
  if (wait <= 0) return;
  const spec = event.detail.swapOverride || hold.source?.getAttribute("hx-swap") || "innerHTML";
  if (!spec.includes("swap:")) event.detail.swapOverride = `${spec} swap:${wait}ms`;
});

document.body.addEventListener("htmx:afterRequest", (event) => {
  const source = event.detail.elt;
  if (!(source instanceof Element) || !source.isConnected) return;
  if (source.matches("[data-busy]")) release(source);
  source.querySelectorAll("[data-busy]").forEach(release);
});
