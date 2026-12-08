/* A cover picture fades in over its spinner once it has loaded. A picture that fails
   leaves the title-page placeholder.

   Listen first, then check img.complete. The first row is usually cached, so its
   load event can fire in the gap between those two steps and leave the spinner up. */
function watchCovers(root) {
  const scope = root && root.querySelectorAll ? root : document;
  scope.querySelectorAll(".cover img").forEach((img) => {
    const cover = img.closest(".cover");
    if (!cover || cover.classList.contains("is-loaded") || cover.classList.contains("is-missing")) return;
    const ready = () => {
      cover.classList.remove("is-pending");
      cover.classList.add("is-loaded");
    };
    const missing = () => {
      cover.classList.remove("is-pending");
      cover.classList.add("is-missing");
    };
    if (!img.dataset.watched) {
      img.dataset.watched = "1";
      img.addEventListener("load", ready);
      img.addEventListener("error", missing);
    }
    if (img.complete && img.naturalWidth > 0) ready();
    else if (img.complete) missing();
  });
}

document.addEventListener("DOMContentLoaded", () => watchCovers(document));
document.body.addEventListener("htmx:afterSwap", (event) => watchCovers(event.detail.elt || document));
document.body.addEventListener("htmx:afterSettle", (event) => watchCovers(event.detail.elt || document));
