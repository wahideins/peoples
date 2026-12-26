// Titik masuk front-end: jam, kontrol, dan pemuat panel berbasis HTML dari server.
import { startClock } from "./modules/clock.js";
import { initControls } from "./modules/controls.js";
import { refreshDependents, startPolling } from "./modules/panels.js";
import { initStreamBridge } from "./modules/stream-bridge.js";
import { config } from "./config.js";
import { subscribe } from "./state.js";

// Saat state berubah: muat ulang panel yang bergantung padanya.
subscribe((_state, changedKeys) => refreshDependents(changedKeys));

initControls();
startClock();
if (config.page === "stream") initStreamBridge();
// Panel hanya ada di halaman Stream (tab kamera) dan Analisis; Pengaturan tidak memakai polling panel.
if (config.page !== "settings") startPolling();
