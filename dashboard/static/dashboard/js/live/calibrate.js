/* Kalibrasi garis hitung dengan klik di atas video: titik 1 & 2 = ujung garis, titik 3 = sisi DALAM.
 * Hasilnya JSON yang disalin ke calibration/<id-kamera>.json atau disimpan langsung (hanya dari komputer server). Worker memuat ulang berkas itu otomatis. */
(function () {
  const $ = (id) => document.getElementById(id);
  const STEPS = [
    'Klik titik 1: ujung pertama garis hitung (mis. satu sisi pintu).',
    'Klik titik 2: ujung kedua garis.',
    'Klik titik 3: satu titik di sisi DALAM (area toko). Orang yang melewati garis ke arah ini dihitung masuk.',
    'Selesai. Klik "Simpan garis".',
  ];
  let opts = null, on = false, pts = [], saved = null;

  function build() {
    if (pts.length < 2) return null;
    const line = { p1: pts[0], p2: pts[1], label: 'Garis hitung' };
    if (pts.length >= 3) line.inside = pts[2];
    return line;
  }

  function render() {
    $('lv-calib-step').textContent = STEPS[Math.min(pts.length, 3)];
    const line = build();
    // Pratinjau sebelum titik ke-3: garis tanpa panah. Overlay hanya menggambar garis bila ada p1/p2.
    opts.setLine(line);
    const cam = opts.getCam();
    const json = pts.length >= 3 ? JSON.stringify({ line }, null, 2) : '';
    $('lv-calib-json').value = json;
    $('lv-calib-help').textContent = pts.length >= 3
      ? 'Klik "Simpan garis" untuk menerapkan. Zona yang sudah ada tetap dipertahankan.'
      : '';
  }

  function open() {
    on = true; pts = [];
    saved = opts.getLine();
    $('lv-calib').hidden = false;
    opts.canvas.classList.add('is-calibrating');
    render();
  }

  function stop(restore) {
    if (!on) return;
    on = false;
    opts.canvas.classList.remove('is-calibrating');
    $('lv-calib').hidden = true;
    if (restore) opts.setLine(saved); // batal: kembalikan garis dari server
  }

  const L = ((window.PS = window.PS || {}).live = window.PS.live || {});
  L.calibrate = {
    active: () => on,
    reset: () => stop(false),
    init(o) {
      opts = o;
      $('lv-calib-btn').addEventListener('click', () => (on ? stop(true) : open()));
      $('lv-calib-close').addEventListener('click', () => stop(false));
      $('lv-calib-undo').addEventListener('click', () => { pts.pop(); render(); });
      $('lv-calib-reset').addEventListener('click', () => { pts = []; render(); });
      $('lv-calib-save').addEventListener('click', async () => {
        const line = build();
        if (!line || !line.inside) { $('lv-calib-help').textContent = 'Lengkapi 3 titik dulu.'; return; }
        try {
          await window.PS.api.saveCalibration(opts.getCam().id, { line, zones: opts.getZones() });
          stop(false);
        } catch (e) {
          $('lv-calib-help').textContent = e.message;
        }
      });
      $('lv-calib-copy').addEventListener('click', async () => {
        const ta = $('lv-calib-json');
        if (!ta.value) return;
        try { await navigator.clipboard.writeText(ta.value); } catch (e) { ta.select(); document.execCommand('copy'); }
      });
      o.canvas.addEventListener('click', (e) => {
        if (!on || pts.length >= 3) return;
        const v = o.getView(), r = o.canvas.getBoundingClientRect();
        const x = (e.clientX - r.left - v.x) / v.w, y = (e.clientY - r.top - v.y) / v.h;
        if (x < 0 || x > 1 || y < 0 || y > 1) return;
        pts.push([Math.round(x * 1e4) / 1e4, Math.round(y * 1e4) / 1e4]);
        render();
      });
    },
  };
})();
