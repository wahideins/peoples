// Akses ke endpoint Django: potongan HTML panel.
import { panelUrl } from "./config.js";

export async function fetchPanel(name, state, signal) {
  const query = new URLSearchParams({ camera: state.camera, range: state.range });
  const response = await fetch(`${panelUrl(name)}?${query}`, { signal, headers: { Accept: "text/html" } });
  if (!response.ok) {
    throw new Error(`Panel "${name}" gagal dimuat (HTTP ${response.status})`);
  }
  return response.text();
}
