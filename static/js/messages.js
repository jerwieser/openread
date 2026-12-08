// Load Bootstrap once from this relative path. Pages must not also <script>
// the hashed bundle: the browser treats that as a second module, registers
// every data-api twice, and a drawer or menu click opens then closes again.
import "../vendor/bootstrap.bundle.min.js";

// Flash messages use Bootstrap's alert. They close on their own after the
// same delay as a toast, and the close button still dismisses one immediately.
const DEFAULT_DELAY = 5000;

function dismiss(alert) {
  if (!alert.isConnected) return;
  const button = alert.querySelector("[data-bs-dismiss='alert']");
  if (button) button.click();
  else alert.remove();
}

function arm(alert) {
  if (alert.dataset.autohideArmed) return;
  alert.dataset.autohideArmed = "1";
  const delay = Number(alert.dataset.bsDelay);
  window.setTimeout(() => dismiss(alert), Number.isFinite(delay) && delay > 0 ? delay : DEFAULT_DELAY);
}

function scan(root) {
  (root || document).querySelectorAll("#flash .alert").forEach(arm);
}

scan();

const flash = document.getElementById("flash");
if (flash) new MutationObserver(() => scan(flash)).observe(flash, { childList: true, subtree: true });
