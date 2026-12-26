// Jembatan ke panel video (skrip klasik di js/live/): tab kamera <-> pemutar langsung.
//  - klik tab kamera  -> 'ps:camera-select'  (pemutar memuat kamera itu)
//  - pemutar memuat   -> 'ps:camera-active'  (tab dan URL mengikuti)
//  - kamera berubah   -> 'ps:cameras-changed' (daftar tab dimuat ulang)
import { refreshPanel } from "./panels.js";
import { qs } from "../utils/dom.js";
import { getState, setState, subscribe } from "../state.js";

export function initStreamBridge() {
  subscribe((_state, changed) => {
    if (changed.includes("camera")) {
      document.dispatchEvent(new CustomEvent("ps:camera-select", { detail: { camera: getState().camera } }));
    }
  });
  document.addEventListener("ps:camera-active", (event) => {
    const id = event.detail && event.detail.camera;
    if (id) setState({ camera: id });
  });
  document.addEventListener("ps:cameras-changed", () => {
    const tabs = qs('[data-panel="camera_tabs"]');
    if (tabs) refreshPanel(tabs, { force: true });
  });
}
