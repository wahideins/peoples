/* Editor zona: klik titik di atas video untuk membuat poligon, simpan ke server. */
(function () {
  const $ = (id) => document.getElementById(id);
  const { api } = window.PS;
  let opts = null, on = false, pts = [];

  const say = (text) => { $('lv-zone-msg').textContent = text; };

  function list() {
    $('lv-zone-list').replaceChildren(...opts.getZones().map((z) => {
      const li = document.createElement('li');
      const del = document.createElement('button');
      del.type = 'button';
      del.className = 'lv__btn lv__btn--sm';
      del.textContent = 'Hapus';
      del.addEventListener('click', () => {
        if (del.dataset.sure) save(opts.getZones().filter((x) => x.id !== z.id), 'Zona dihapus.');
        else { del.dataset.sure = '1'; del.textContent = 'Yakin hapus?'; }
      });
      li.append(z.name + ' ', del);
      return li;
    }));
  }

  async function save(zones, done) {
    try {
      const saved = await api.saveCalibration(opts.getCam().id, { line: opts.getLine(), zones });
      opts.setZones(saved.zones);
      pts = [];
      $('lv-zone-name').value = '';
      list();
      say(done);
      return true;
    } catch (e) {
      say(e.message);
      return false;
    }
  }

  function stop() {
    if (!on) return;
    on = false;
    pts = [];
    $('lv-zone-name').value = '';
    opts.canvas.classList.remove('is-calibrating');
    $('lv-zones').hidden = true;
  }

  /** Digambar tiap frame oleh controller, dalam koordinat area video. */
  function draw(ctx, view) {
    if (!on) return;
    const path = (points) => {
      ctx.beginPath();
      points.forEach(([x, y], i) => ctx[i ? 'lineTo' : 'moveTo'](x * view.w, y * view.h));
    };
    ctx.lineWidth = 2;
    ctx.strokeStyle = '#60a5fa';
    opts.getZones().forEach((z) => { path(z.polygon); ctx.closePath(); ctx.stroke(); });
    ctx.strokeStyle = ctx.fillStyle = '#fbbf24';
    path(pts);
    if (pts.length > 2) ctx.closePath();
    ctx.stroke();
    pts.forEach(([x, y]) => ctx.fillRect(x * view.w - 3, y * view.h - 3, 6, 6));
  }

  const L = ((window.PS = window.PS || {}).live = window.PS.live || {});
  L.zoneEditor = {
    active: () => on,
    reset: stop,
    draw,
    init(o) {
      opts = o;
      $('lv-zone-btn').addEventListener('click', () => {
        if (on) { stop(); return; }
        if (L.calibrate.active()) $('lv-calib-btn').click();
        on = true;
        pts = [];
        say('');
        list();
        $('lv-zones').hidden = false;
        opts.canvas.classList.add('is-calibrating');
      });
      $('lv-calib-btn').addEventListener('click', stop);
      $('lv-zone-cancel').addEventListener('click', stop);
      $('lv-zone-undo').addEventListener('click', () => { pts.pop(); });
      // Selesai = simpan poligon yang sedang digambar, terapkan, lalu tutup editor.
      $('lv-zone-close').addEventListener('click', async () => {
        const typed = $('lv-zone-name').value.trim();
        if (!pts.length && !typed) { stop(); return; }
        if (pts.length < 3) { say('Perlu minimal 3 titik. Tekan Batal untuk keluar tanpa menyimpan.'); return; }
        const zones = opts.getZones();
        const name = typed || 'Zona ' + (zones.length + 1);
        const btn = $('lv-zone-close');
        btn.disabled = true; // cegah zona ganda karena klik dua kali
        const ok = await save([...zones, { id: 'z' + Date.now().toString(36), name, polygon: pts }], '');
        btn.disabled = false;
        if (ok) stop();
      });
      o.canvas.addEventListener('click', (e) => {
        if (!on) return;
        const v = o.getView(), r = o.canvas.getBoundingClientRect();
        const x = (e.clientX - r.left - v.x) / v.w, y = (e.clientY - r.top - v.y) / v.h;
        if (x < 0 || x > 1 || y < 0 || y > 1) return;
        pts.push([Math.round(x * 1e4) / 1e4, Math.round(y * 1e4) / 1e4]);
      });
    },
  };
})();
