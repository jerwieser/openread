/* A cover picture fades in over its spinner once it has loaded. A picture that fails
   leaves the title-page placeholder. */
function watchCovers(root) {
  const scope = root && root.querySelectorAll ? root : document;
  scope.querySelectorAll(".cover img").forEach((img) => {
    if (img.dataset.watched) return;
    img.dataset.watched = "1";
    const cover = img.closest(".cover");
    if (!cover) return;
    const ready = () => {
      cover.classList.remove("is-pending");
      cover.classList.add("is-loaded");
    };
    const missing = () => {
      cover.classList.remove("is-pending");
      cover.classList.add("is-missing");
    };
    if (img.complete && img.naturalWidth > 0) ready();
    img.addEventListener("load", ready);
    img.addEventListener("error", missing);
  });
}

document.addEventListener("DOMContentLoaded", () => watchCovers(document));
document.body.addEventListener("htmx:afterSwap", (event) => watchCovers(event.detail.elt || document));
