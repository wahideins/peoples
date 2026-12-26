// Kontrol pengguna: pilih kamera dan periode. Memakai delegasi event karena panel diganti ulang oleh panels.js.
import { setState } from "../state.js";

const ACTIONS = {
  "select-camera": (button) => setState({ camera: button.dataset.camera }),
  "select-range": (button) => setState({ range: button.dataset.range }),
};

export function initControls() {
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button || !(button.dataset.action in ACTIONS)) return;
    ACTIONS[button.dataset.action](button);
  });
}
