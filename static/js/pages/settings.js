/* Halaman Pengaturan: editor zona dan garis hitung di atas gambar kamera.
 *
 * Semua koordinat disimpan ternormalisasi (0-1, kiri-atas = 0,0) agar tidak bergantung resolusi.
 * Perubahan baru berlaku setelah Simpan (calibration/<id>.json); pipeline memuat ulang dalam beberapa detik.
 */
(function () {
  const root = document.getElementById('app');
  const dialog = document.getElementById('zone-dialog');   // halaman Stream: editor hidup di dialog dan baru dimuat saat dibuka
  const isOpen = () => !dialog || dialog.open;
  const $ = (id) => document.getElementById(id);
  const COLORS = ['#3b82f6', '#f59e0b', '#10b981', '#ec4899', '#8b5cf6', '#14b8a6'];
  const HIT = 11;          // jari-jari tangkap titik, px
  const CLOSE_HIT = 14;    // jarak ke titik pertama yang menutup poligon, px
  const DEFAULT_MIN_DWELL = 3;

  const st = {
    cameras: [], cam: null, editable: true, detect: false,
    zones: [], line: null, saved: '',
    tool: 'select', drawing: null, cursor: null, selected: null, drag: null,
    imgW: 16, imgH: 9, imageOk: false, saving: false,
  };

  const els = {
    stage: $('st-stage'), img: $('st-image'), canvas: $('st-canvas'), msg: $('st-msg'), hint: $('st-hint'),
  };
  const ctx = els.canvas.getContext('2d');

  // ---------- util ----------
  const urlFor = (key, id) => root.dataset[key].replace('__ID__', encodeURIComponent(id));
  const cookie = (name) => (document.cookie.split('; ').find((c) => c.startsWith(name + '=')) || '').split('=')[1] || '';
  const clamp01 = (v) => Math.min(1, Math.max(0, v));
  const snapshotOf = () => JSON.stringify({ line: st.line, zones: st.zones });
  const dirty = () => !!st.cam && snapshotOf() !== st.saved;
  const colorOf = (i) => COLORS[i % COLORS.length];

  function pointInPoly(p, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  function nextZoneId() {
    const used = new Set(st.zones.map((z) => z.id));
    let n = st.zones.length + 1;
    while (used.has('z' + n)) n++;
    return 'z' + n;
  }

  function setStatus(text, kind) {
    const el = $('st-status');
    el.textContent = text || '';
    el.className = 'st__status' + (kind ? ' st__status--' + kind : '');
  }

  // ---------- gambar & kanvas ----------
  function size() {
    const r = els.stage.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.round(r.width * dpr), h = Math.round(r.height * dpr);
    if (els.canvas.width !== w || els.canvas.height !== h) { els.canvas.width = w; els.canvas.height = h; }
    return { w: r.width, h: r.height, dpr };
  }

  const toPx = (p, s) => [p[0] * s.w, p[1] * s.h];

  function toNorm(e) {
    const r = els.canvas.getBoundingClientRect();
    return [clamp01((e.clientX - r.left) / r.width), clamp01((e.clientY - r.top) / r.height)];
  }

  function path(poly, s, close) {
    ctx.beginPath();
    poly.forEach((p, i) => { const [x, y] = toPx(p, s); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
    if (close) ctx.closePath();
  }

  function dot(p, s, r, fill) {
    const [x, y] = toPx(p, s);
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = '#fff'; ctx.stroke();
  }

  function label(text, x, y, color) {
    ctx.font = '600 12px system-ui, sans-serif';
    const w = ctx.measureText(text).width + 10;
    ctx.fillStyle = color; ctx.fillRect(x, y - 16, w, 18);
    ctx.fillStyle = '#fff'; ctx.fillText(text, x + 5, y - 3);
  }

  function drawLine(s) {
    const L = st.line; if (!L) return;
    const a = toPx(L.p1, s), b = toPx(L.p2, s), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke();
    const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1;
    let nx = -dy / len, ny = dx / len;
    const ins = toPx(L.inside, s);
    if (nx * (ins[0] - m[0]) + ny * (ins[1] - m[1]) < 0) { nx = -nx; ny = -ny; }
    const tip = [m[0] + nx * 34, m[1] + ny * 34];
    ctx.beginPath(); ctx.moveTo(...m); ctx.lineTo(...tip);
    ctx.lineTo(tip[0] - nx * 9 - ny * 6, tip[1] - ny * 9 + nx * 6); ctx.moveTo(...tip);
    ctx.lineTo(tip[0] - nx * 9 + ny * 6, tip[1] - ny * 9 - nx * 6); ctx.stroke();
    label(L.label || 'Garis hitung', Math.min(a[0], b[0]), Math.min(a[1], b[1]) - 4, '#0284c7');
    [L.p1, L.p2].forEach((p) => dot(p, s, 6, '#0284c7'));
    dot(L.inside, s, 5, '#0369a1');
  }

  function render() {
    const s = size();
    ctx.setTransform(s.w ? els.canvas.width / s.w : 1, 0, 0, s.h ? els.canvas.height / s.h : 1, 0, 0);
    ctx.clearRect(0, 0, s.w, s.h);

    st.zones.forEach((z, i) => {
      const sel = z.id === st.selected, c = colorOf(i);
      path(z.polygon, s, true);
      ctx.fillStyle = c + (sel ? '55' : '33'); ctx.fill();
      ctx.lineWidth = sel ? 3 : 2; ctx.strokeStyle = c; ctx.stroke();
      const [x, y] = toPx(z.polygon[0], s);
      label(z.name, x + 4, y + 18, c);
      if (sel && st.tool === 'select') z.polygon.forEach((p) => dot(p, s, 6, c));
    });
    drawLine(s);

    const d = st.drawing;
    if (d && d.pts.length) {
      const preview = st.cursor && d.pts.length ? [...d.pts, st.cursor] : d.pts;
      ctx.setLineDash([6, 4]); ctx.lineWidth = 2; ctx.strokeStyle = d.type === 'line' ? '#38bdf8' : '#fff';
      path(d.type === 'zone' ? preview : preview.slice(0, 2), s, false); ctx.stroke(); ctx.setLineDash([]);
      d.pts.forEach((p, i) => dot(p, s, i === 0 && d.type === 'zone' ? 7 : 5, d.type === 'line' ? '#0284c7' : '#64748b'));
    }
  }

  function loadImage() {
    els.msg.hidden = false; els.msg.textContent = 'Memuat gambar kamera… (bisa sampai beberapa detik)';
    st.imageOk = false;
    els.img.src = urlFor('urlSnapshot', st.cam.id) + '?t=' + Date.now();
  }

  els.img.addEventListener('load', () => {
    st.imageOk = true; st.imgW = els.img.naturalWidth || 16; st.imgH = els.img.naturalHeight || 9;
    els.stage.style.aspectRatio = `${st.imgW} / ${st.imgH}`;
    els.msg.hidden = true; render();
  });
  els.img.addEventListener('error', () => {
    st.imageOk = false; els.msg.hidden = false;
    els.msg.textContent = 'Belum ada gambar dari kamera. Periksa koneksi kamera di halaman Stream, lalu klik "Ambil ulang gambar". Zona tetap bisa digambar, tetapi tanpa latar.';
  });
  window.addEventListener('resize', render);

  // ---------- hint & alat ----------
  const HINTS = {
    select: 'Klik zona untuk memilih. Seret titik sudut untuk mengubah bentuk, atau seret bagian dalam zona untuk memindahkannya.',
    zone: 'Klik titik-titik sudut zona. Tutup dengan klik titik pertama, tombol "Selesai zona", atau Enter. Backspace mengurungkan titik, Esc membatalkan.',
    line: 'Klik dua ujung garis (mis. di pintu), lalu klik satu titik di sisi DALAM (area toko).',
  };
  const LINE_STEPS = ['Klik ujung pertama garis.', 'Klik ujung kedua garis.', 'Klik satu titik di sisi DALAM (area toko).'];

  function refreshHint() {
    if (!st.editable) { els.hint.textContent = 'Mode lihat saja.'; return; }
    els.hint.textContent = st.tool === 'line' && st.drawing ? LINE_STEPS[Math.min(st.drawing.pts.length, 2)] : HINTS[st.tool];
  }

  function setTool(tool) {
    if (!st.editable && tool !== 'select') return;
    st.tool = tool; st.drawing = null; st.cursor = null; st.drag = null;
    document.querySelectorAll('[data-tool]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.tool === tool)));
    els.stage.dataset.tool = tool;
    syncToolActions(); refreshHint(); render();
  }

  function syncToolActions() {
    const drawing = !!st.drawing && st.drawing.pts.length > 0;
    $('st-finish').hidden = !(st.tool === 'zone' && drawing && st.drawing.pts.length >= 3);
    $('st-undo').hidden = !drawing;
    $('st-cancel').hidden = !drawing;
  }

  // ---------- operasi ----------
  function finishZone() {
    const d = st.drawing;
    if (!d || d.type !== 'zone' || d.pts.length < 3) return;
    const id = nextZoneId();
    st.zones.push({ id, name: 'Zona ' + (st.zones.length + 1), min_dwell_s: DEFAULT_MIN_DWELL, polygon: d.pts.map((p) => [...p]) });
    st.selected = id; st.drawing = null; st.cursor = null;
    setTool('select'); changed();
    const input = document.querySelector(`[data-zone="${id}"] input[type="text"]`);
    if (input) { input.focus(); input.select(); }
  }

  function removeZone(id) {
    st.zones = st.zones.filter((z) => z.id !== id);
    if (st.selected === id) st.selected = null;
    changed();
  }

  function flipLine() {
    const L = st.line; if (!L) return;
    // Cerminkan titik "dalam" terhadap garis.
    const dx = L.p2[0] - L.p1[0], dy = L.p2[1] - L.p1[1], d2 = dx * dx + dy * dy || 1;
    const t = ((L.inside[0] - L.p1[0]) * dx + (L.inside[1] - L.p1[1]) * dy) / d2;
    const fx = L.p1[0] + t * dx, fy = L.p1[1] + t * dy;
    L.inside = [clamp01(2 * fx - L.inside[0]), clamp01(2 * fy - L.inside[1])];
    changed();
  }

  function changed() { renderZones(); renderLine(); syncSave(); render(); }

  function syncSave() {
    const isDirty = dirty();
    $('st-save').disabled = !st.editable || !isDirty || st.saving;
    $('st-revert').disabled = !st.editable || !isDirty || st.saving;
    if (isDirty && !st.saving) setStatus('Ada perubahan yang belum disimpan.', '');
  }

  // ---------- panel samping ----------
  function renderZones() {
    const ul = $('st-zones');
    $('st-zones-empty').hidden = st.zones.length > 0;
    const items = st.zones.map((z, i) => {
      const li = document.createElement('li');
      li.className = 'st__zone'; li.dataset.zone = z.id; li.setAttribute('aria-selected', String(z.id === st.selected));
      const head = document.createElement('div'); head.className = 'st__zone-head';
      const sw = document.createElement('i'); sw.className = 'st__swatch'; sw.style.background = colorOf(i);
      const name = document.createElement('input'); name.type = 'text'; name.value = z.name; name.maxLength = 60;
      name.setAttribute('aria-label', 'Nama zona'); name.disabled = !st.editable;
      name.addEventListener('input', () => { z.name = name.value; syncSave(); render(); });
      name.addEventListener('blur', () => { if (!z.name.trim()) { z.name = z.id; name.value = z.name; changed(); } });
      const del = document.createElement('button'); del.type = 'button'; del.className = 'lv__btn lv__btn--sm st__del';
      del.textContent = 'Hapus'; del.disabled = !st.editable;
      del.addEventListener('click', (e) => { e.stopPropagation(); removeZone(z.id); });
      head.append(sw, name, del);
      const meta = document.createElement('label'); meta.className = 'st__zone-meta';
      const num = document.createElement('input'); num.type = 'number'; num.min = '0'; num.max = '3600'; num.step = '1';
      num.value = z.min_dwell_s; num.disabled = !st.editable; num.setAttribute('aria-label', 'Waktu minimum dihitung sebagai kunjungan (detik)');
      num.addEventListener('input', () => { const v = parseFloat(num.value); z.min_dwell_s = Number.isFinite(v) ? Math.min(3600, Math.max(0, v)) : DEFAULT_MIN_DWELL; syncSave(); });
      meta.append('Dihitung bila ≥', num, 'detik');
      const staffRow = document.createElement('label'); staffRow.className = 'st__zone-meta';
      const staff = document.createElement('input'); staff.type = 'checkbox'; staff.checked = !!z.staff; staff.disabled = !st.editable;
      staff.setAttribute('aria-label', 'Zona khusus staf');
      staff.addEventListener('change', () => { if (staff.checked) z.staff = true; else delete z.staff; syncSave(); });
      staff.addEventListener('click', (e) => e.stopPropagation());
      staffRow.append(staff, 'Zona khusus staf (orang di sini bukan pengunjung)');
      li.append(head, meta, staffRow);
      li.addEventListener('click', () => { st.selected = z.id; setTool('select'); renderZones(); render(); });
      return li;
    });
    ul.replaceChildren(...items);
  }

  function renderLine() {
    $('st-line-empty').hidden = !!st.line;
    $('st-line-box').hidden = !st.line;
    if (st.line) { const inp = $('st-line-label'); if (document.activeElement !== inp) inp.value = st.line.label || ''; inp.disabled = !st.editable; }
    $('st-line-flip').disabled = $('st-line-del').disabled = !st.editable;
  }

  // ---------- pointer ----------
  function px(p) { const r = els.canvas.getBoundingClientRect(); return [p[0] * r.width, p[1] * r.height]; }
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

  function hitHandle(p) {
    const q = px(p);
    if (st.line) {
      for (const key of ['p1', 'p2', 'inside']) if (dist(px(st.line[key]), q) <= HIT) return { kind: 'line', key };
    }
    const sel = st.zones.find((z) => z.id === st.selected);
    if (sel) {
      for (let i = 0; i < sel.polygon.length; i++) if (dist(px(sel.polygon[i]), q) <= HIT) return { kind: 'vertex', zone: sel, index: i };
    }
    return null;
  }

  els.canvas.addEventListener('pointerdown', (e) => {
    if (!st.editable && st.tool !== 'select') return;
    const p = toNorm(e);
    els.canvas.setPointerCapture(e.pointerId);

    if (st.tool === 'zone') {
      if (!st.drawing) st.drawing = { type: 'zone', pts: [] };
      const pts = st.drawing.pts;
      if (pts.length >= 3 && dist(px(pts[0]), px(p)) <= CLOSE_HIT) { finishZone(); return; }
      pts.push(p); syncToolActions(); render(); return;
    }
    if (st.tool === 'line') {
      if (!st.drawing) st.drawing = { type: 'line', pts: [] };
      st.drawing.pts.push(p);
      if (st.drawing.pts.length === 3) {
        const [p1, p2, inside] = st.drawing.pts;
        if (dist(px(p1), px(p2)) < 8) { st.drawing.pts = [p1]; refreshHint(); render(); return; }
        st.line = { p1, p2, inside, label: (st.line && st.line.label) || 'Garis hitung' };
        st.drawing = null; setTool('select'); changed(); return;
      }
      syncToolActions(); refreshHint(); render(); return;
    }

    // select
    const h = st.editable ? hitHandle(p) : null;
    if (h) { st.drag = { ...h, moved: false }; return; }
    for (let i = st.zones.length - 1; i >= 0; i--) {
      if (pointInPoly(p, st.zones[i].polygon)) {
        st.selected = st.zones[i].id;
        st.drag = st.editable ? { kind: 'body', zone: st.zones[i], last: p, moved: false } : null;
        renderZones(); render(); return;
      }
    }
    st.selected = null; renderZones(); render();
  });

  els.canvas.addEventListener('pointermove', (e) => {
    const p = toNorm(e);
    if (st.drawing) { st.cursor = p; render(); }
    const d = st.drag; if (!d) return;
    d.moved = true;
    if (d.kind === 'vertex') d.zone.polygon[d.index] = p;
    else if (d.kind === 'line') st.line[d.key] = p;
    else if (d.kind === 'body') {
      let dx = p[0] - d.last[0], dy = p[1] - d.last[1];
      const xs = d.zone.polygon.map((q) => q[0]), ys = d.zone.polygon.map((q) => q[1]);
      dx = Math.min(1 - Math.max(...xs), Math.max(-Math.min(...xs), dx));   // jangan keluar dari gambar
      dy = Math.min(1 - Math.max(...ys), Math.max(-Math.min(...ys), dy));
      d.zone.polygon = d.zone.polygon.map((q) => [q[0] + dx, q[1] + dy]);
      d.last = [d.last[0] + dx, d.last[1] + dy];
    }
    syncSave(); render();
  });

  const endDrag = () => {
    if (st.drag && st.drag.moved) {
      // Pembulatan agar JSON rapi dan perbandingan "berubah" stabil.
      const rnd = (q) => [Math.round(q[0] * 1e4) / 1e4, Math.round(q[1] * 1e4) / 1e4];
      st.zones.forEach((z) => { z.polygon = z.polygon.map(rnd); });
      if (st.line) { ['p1', 'p2', 'inside'].forEach((k) => { st.line[k] = rnd(st.line[k]); }); }
      changed();
    }
    st.drag = null;
  };
  els.canvas.addEventListener('pointerup', endDrag);
  els.canvas.addEventListener('pointercancel', endDrag);
  els.canvas.addEventListener('pointerleave', () => { if (st.drawing) { st.cursor = null; render(); } });
  els.canvas.addEventListener('dblclick', () => { if (st.tool === 'zone') finishZone(); });

  document.addEventListener('keydown', (e) => {
    if (e.target.closest('input, select, textarea')) return;
    if (e.key === 'Enter') finishZone();
    else if (e.key === 'Escape') { if (st.drawing) { st.drawing = null; syncToolActions(); refreshHint(); render(); } else { st.selected = null; renderZones(); render(); } }
    else if (e.key === 'Backspace' && st.drawing) { e.preventDefault(); st.drawing.pts.pop(); if (!st.drawing.pts.length) st.drawing = null; syncToolActions(); refreshHint(); render(); }
    else if (e.key === 'Delete' && st.selected && st.editable && st.tool === 'select') removeZone(st.selected);
  });

  document.querySelectorAll('[data-tool]').forEach((b) => b.addEventListener('click', () => setTool(b.dataset.tool)));
  $('st-finish').addEventListener('click', finishZone);
  $('st-undo').addEventListener('click', () => {
    if (!st.drawing) return;
    st.drawing.pts.pop(); if (!st.drawing.pts.length) st.drawing = null;
    syncToolActions(); refreshHint(); render();
  });
  $('st-cancel').addEventListener('click', () => { st.drawing = null; syncToolActions(); refreshHint(); render(); });
  $('st-line-flip').addEventListener('click', flipLine);
  $('st-line-del').addEventListener('click', () => { st.line = null; changed(); });
  $('st-line-label').addEventListener('input', (e) => { if (st.line) { st.line.label = e.target.value; syncSave(); render(); } });
  $('st-refresh').addEventListener('click', () => { if (st.cam) loadImage(); });

  // ---------- muat & simpan ----------
  function adopt(data) {
    st.zones = (data.zones || []).map((z) => ({ id: z.id, name: z.name, min_dwell_s: z.min_dwell_s ?? DEFAULT_MIN_DWELL, ...(z.staff ? { staff: true } : {}), polygon: z.polygon.map((p) => [...p]) }));
    st.line = data.line ? { p1: [...data.line.p1], p2: [...data.line.p2], inside: [...data.line.inside], label: data.line.label || 'Garis hitung' } : null;
    st.saved = snapshotOf();
  }

  async function loadCalibration() {
    setStatus('Memuat…');
    const res = await fetch(urlFor('urlCalibration', st.cam.id), { headers: { Accept: 'application/json' } });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    st.editable = root.dataset.editable === 'true' && data.editable !== false;
    st.detect = !!data.detect;
    adopt(data);
    st.selected = null;
    $('st-locked').hidden = st.editable;
    document.querySelectorAll('[data-tool]').forEach((b) => { if (b.dataset.tool !== 'select') b.disabled = !st.editable; });
    $('st-sub').textContent = st.detect
      ? 'Gambar zona di atas tampilan kamera. Dwell time dihitung dari kapan orang masuk sampai keluar zona.'
      : 'Deteksi belum aktif untuk kamera ini (PS_DETECT=true). Zona tetap bisa disiapkan dan akan dipakai setelah deteksi aktif.';
    setStatus(data.error ? 'Berkas kalibrasi bermasalah: ' + data.error : '', data.error ? 'err' : '');
    setTool('select'); changed();
    syncSave();
  }

  async function save() {
    if (!st.editable || st.saving || !dirty()) return;
    st.saving = true; syncSave(); setStatus('Menyimpan…');
    try {
      const res = await fetch(urlFor('urlCalibration', st.cam.id), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': decodeURIComponent(cookie('csrftoken')) },
        body: JSON.stringify({ line: st.line, zones: st.zones }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || 'HTTP ' + res.status);
      const keep = st.selected;
      adopt(data); st.selected = st.zones.some((z) => z.id === keep) ? keep : null;
      setStatus('Tersimpan. Pipeline deteksi memuat ulang dalam beberapa detik.', 'ok');
    } catch (err) {
      setStatus('Gagal menyimpan: ' + err.message, 'err');
    } finally {
      st.saving = false; changed();
    }
  }

  $('st-save').addEventListener('click', save);
  $('st-revert').addEventListener('click', async () => { try { await loadCalibration(); setStatus('Perubahan dibatalkan.'); } catch (e) { setStatus('Gagal memuat: ' + e.message, 'err'); } });
  function beforeUnload(e) { if (dirty()) { e.preventDefault(); e.returnValue = ''; } }
  window.addEventListener('beforeunload', beforeUnload);

  // ---------- dwell saat ini ----------
  const fmtSec = (s) => (s < 60 ? Math.round(s) + ' dtk' : Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0'));

  async function pollDwell() {
    if (!st.cam || document.hidden || !isOpen()) return;
    const sec = $('st-live');
    if (!sec) return;
    try {
      const res = await fetch(root.dataset.urlDwell + '?camera=' + encodeURIComponent(st.cam.id), { headers: { Accept: 'application/json' } });
      const d = await res.json();
      const real = d.source === 'model' && d.camera === st.cam.id;
      sec.hidden = false;
      $('st-live-tag').hidden = !real;
      $('st-live-tag').textContent = real ? 'Data nyata' : '';
      $('st-live-table').hidden = !real;
      $('st-live-hint').textContent = real
        ? (d.zones.length ? 'Zona yang baru disimpan muncul di sini setelah beberapa detik.' : 'Belum ada zona tersimpan.')
        : 'Belum ada data nyata: aktifkan deteksi (PS_DETECT=true) untuk kamera ini dan simpan minimal satu zona.';
      const rows = (real ? d.zones : []).map((z) => {
        const tr = document.createElement('tr');
        [z.name, z.inside, z.visitors, z.visitors ? fmtSec(z.avg) : '–', z.visitors ? fmtSec(z.median) : '–', z.visitors ? fmtSec(z.p90) : '–', z.visitors ? fmtSec(z.max) : '–', fmtSec(z.min_dwell_s)]
          .forEach((v, i) => { const td = document.createElement('td'); if (i) td.className = 'num'; td.textContent = v; tr.append(td); });
        return tr;
      });
      $('st-live-table').querySelector('tbody').replaceChildren(...rows);
    } catch (e) { /* jaringan putus sesaat: coba lagi pada putaran berikutnya */ }
  }

  // ---------- init ----------
  async function selectCamera(id) {
    st.cam = st.cameras.find((c) => c.id === id) || st.cameras[0];
    try { localStorage.setItem('ps.settings.camera', st.cam.id); } catch (e) { /* abaikan */ }
    $('st-camera').value = st.cam.id;
    st.drawing = null;
    try { await loadCalibration(); } catch (e) { setStatus('Gagal memuat kalibrasi: ' + e.message, 'err'); }
    loadImage(); pollDwell();
  }

  let pollTimer = null;

  async function loadCameras(preferId) {
    let cams = [];
    try {
      const res = await fetch(root.dataset.urlLiveConfig, { headers: { Accept: 'application/json' } });
      cams = (await res.json()).cameras.filter((c) => c.server);
    } catch (e) { /* ditangani di bawah */ }
    const empty = !cams.length;
    $('st-empty').hidden = !empty; $('st-body').hidden = empty; $('st-refresh').hidden = empty;
    if (empty) { st.cameras = []; st.cam = null; $('st-camera-wrap').hidden = true; $('st-live').hidden = true; return; }
    st.cameras = cams;
    const select = $('st-camera');
    select.replaceChildren(...cams.map((c) => { const o = document.createElement('option'); o.value = c.id; o.textContent = c.name; return o; }));
    $('st-camera-wrap').hidden = cams.length < 2;
    let wanted = preferId || (st.cam && cams.some((c) => c.id === st.cam.id) ? st.cam.id : null)
      || new URLSearchParams(location.search).get('camera');
    if (!wanted) { try { wanted = localStorage.getItem('ps.settings.camera'); } catch (e) { /* abaikan */ } }
    await selectCamera(wanted);
  }

  async function init() {
    $('st-camera').addEventListener('change', (e) => {
      if (dirty() && !window.confirm('Perubahan belum disimpan akan hilang. Lanjutkan?')) { e.target.value = st.cam.id; return; }
      selectCamera(e.target.value);
    });
    // Daftar kamera berubah (ditambah/diubah/dihapus di kartu "Kamera").
    document.addEventListener('ps:cameras-changed', (e) => {
      if (!isOpen()) return;
      const gone = st.cam && e.detail && e.detail.removed === st.cam.id;
      if (!gone && dirty() && !window.confirm('Perubahan zona yang belum disimpan akan hilang. Lanjutkan?')) return;
      loadCameras(e.detail && e.detail.focus);
    });
    if (dialog) {
      document.addEventListener('ps:zone-editor-open', async (e) => {
        if (!dialog.open) dialog.showModal();
        await loadCameras(e.detail && e.detail.camera);
        render();
      });
      const tryClose = () => !dirty() || window.confirm('Perubahan zona yang belum disimpan akan hilang. Tutup?');
      dialog.addEventListener('cancel', (e) => { if (!tryClose()) e.preventDefault(); });          // tombol Esc
      dialog.querySelector('[data-close-dialog]').addEventListener('click', () => { if (tryClose()) dialog.close(); });
      dialog.addEventListener('close', () => { st.saved = snapshotOf(); st.drawing = null; });
      window.removeEventListener('beforeunload', beforeUnload);
    } else {
      await loadCameras(null);
    }
    if (!pollTimer) pollTimer = setInterval(pollDwell, 3000);
  }

  init();
})();
