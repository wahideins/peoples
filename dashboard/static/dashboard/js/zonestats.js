/* Tabel statistik zona (data nyata dari pipeline deteksi). Dipakai di halaman video dan analisis. */
(function () {
  const table = document.getElementById('zone-table');
  if (!table) return;
  const { api } = window.PS;
  const note = document.getElementById('zone-note');
  const fmt = (s) => (s < 60 ? Math.round(s) + ' dtk'
    : Math.floor(s / 60) + ' mnt ' + Math.floor(s % 60) + ' dtk');

  function row(z) {
    const tr = document.createElement('tr');
    const who = z.people.map((p) => `#${p.id} (${fmt(p.dwell_s)})`).join(', ') || '–';
    [z.name + (z.hot ? ' 🔥 Hot zone' : ''), z.count, who, z.peak, z.visits,
      fmt(z.avg_s), fmt(z.median_s), fmt(z.max_s), fmt(z.total_s)].forEach((v, i) => {
      const td = document.createElement('td');
      if (i !== 0 && i !== 2) td.className = 'num';
      td.textContent = v;
      tr.append(td);
    });
    return tr;
  }

  async function tick() {
    if (!document.hidden) {
      try {
        const sel = document.getElementById('lv-camera');
        const data = await api.get('zones', sel && sel.value ? { camera: sel.value } : {});
        table.querySelector('tbody').replaceChildren(...data.zones.map(row));
        note.textContent = !data.available ? 'Deteksi tidak aktif untuk kamera ini.'
          : !data.zones.length ? 'Belum ada zona. Buat lewat "Atur zona" di halaman video.'
          : data.camera;
      } catch (e) {
        note.textContent = 'Gagal memuat data zona.';
      }
    }
    setTimeout(tick, 2000);
  }
  tick();
})();
