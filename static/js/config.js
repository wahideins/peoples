// Konfigurasi dibaca dari atribut data-* pada <body> (diisi oleh Django).
const body = document.body;

export const config = {
  page: body.dataset.page,
  panelUrlTemplate: body.dataset.panelUrl, // contoh: "/panels/__name__/"
  refreshMs: Number(body.dataset.refreshMs) || 5000,
};

export function panelUrl(name) {
  return config.panelUrlTemplate.replace("__name__", name);
}
