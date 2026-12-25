/* Halaman Pengaturan: kartu "Model deteksi" (pilih model, ambang, ukuran masukan, FPS; lihat status deteksi). */
(function () {
  const root = document.getElementById('app');
  if (!root || !document.getElementById('mdl-card')) return;
  const $ = (id) => document.getElementById(id);
  const cookie = (n) => (document.cookie.split('; ').find((c) => c.startsWith(n + '=')) || '').split('=')[1] || '';
  const STATE = { loading: 'Memuat model…', running: 'Berjalan', stopped: 'Berhenti', error: 'Galat', unavailable: 'Model tidak tersedia' };
  let busy = false, applied = false;

  function setStatus(text, kind) { const el = $('mdl-status'); el.textContent = text || ''; el.className = 'st__status' + (kind ? ' st__status--' + kind : ''); }

  async function call(method, body) {
    const res = await fetch(root.dataset.urlModel, {
      method,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': decodeURIComponent(cookie('csrftoken')) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || 'HTTP ' + res.status);
    return data;
  }

  function fillForm(d) {
    const sel = $('mdl-model');
    sel.replaceChildren(...d.models.map((m) => {
      const o = document.createElement('option'); o.value = m.name; o.textContent = `${m.name}  (${m.note})`; return o;
    }));
    const s = d.settings;
    sel.value = s.model; $('mdl-conf').value = s.conf; $('mdl-nms').value = s.nms_iou; $('mdl-imgsz').value = s.imgsz; $('mdl-fps').value = s.fps; $('mdl-device').value = s.device || '';
    const editable = d.editable && root.dataset.editable === 'true';
    $('mdl-locked').hidden = editable;
    ['mdl-model', 'mdl-conf', 'mdl-nms', 'mdl-imgsz', 'mdl-fps', 'mdl-device', 'mdl-save', 'mdl-reset'].forEach((i) => { $(i).disabled = !editable; });
    $('mdl-reset').disabled = !editable || !d.overridden;
    const tag = $('mdl-tag'); tag.hidden = !d.overridden; tag.textContent = 'Diubah dari .env';
    const miss = [];
    if (!d.runtimes.onnxruntime) miss.push('onnxruntime (untuk model .onnx: pip install onnxruntime)');
    if (!d.runtimes.ultralytics) miss.push('ultralytics (untuk model .pt: pip install -r requirements-detector.txt)');
    const rt = $('mdl-runtime'); rt.hidden = !miss.length; rt.textContent = miss.length ? 'Belum terpasang di server: ' + miss.join('; ') + '.' : '';
  }

  function fillStatus(d) {
    const rows = d.pipelines.map((p) => {
      const tr = document.createElement('tr');
      const st = STATE[p.state] || p.state;
      [p.name, p.message ? `${st}: ${p.message}` : st, p.inference_ms == null ? '–' : p.inference_ms.toFixed(0), p.fps == null ? '–' : p.fps.toFixed(1)].forEach((v, i) => {
        const td = document.createElement('td'); if (i > 1) td.className = 'num'; td.textContent = v; tr.append(td);
      });
      return tr;
    });
    $('mdl-table').querySelector('tbody').replaceChildren(...rows);
    $('mdl-table').hidden = !rows.length; $('mdl-empty').hidden = !!rows.length;
  }

  async function load(form = true) {
    const res = await fetch(root.dataset.urlModel, { headers: { Accept: 'application/json' } });
    const d = await res.json();
    if (form) fillForm(d);
    fillStatus(d);
    return d;
  }

  function payload() {
    return { model: $('mdl-model').value, conf: $('mdl-conf').value, nms_iou: $('mdl-nms').value, imgsz: $('mdl-imgsz').value, fps: $('mdl-fps').value, device: $('mdl-device').value };
  }

  async function run(fn, doing, done) {
    if (busy) return;
    busy = true; $('mdl-save').disabled = true; setStatus(doing);
    try { const d = await fn(); fillForm(d); fillStatus(d); applied = true; setStatus(done, 'ok'); }
    catch (err) { setStatus('Gagal: ' + err.message, 'err'); }
    finally { busy = false; $('mdl-save').disabled = false; }
  }

  $('mdl-form').addEventListener('submit', (e) => { e.preventDefault(); run(() => call('POST', payload()), 'Menerapkan…', 'Diterapkan. Deteksi dimulai ulang dengan model ini.'); });
  $('mdl-reset').addEventListener('click', () => {
    if (window.confirm('Kembalikan pengaturan model ke nilai .env?')) run(() => call('DELETE'), 'Mengembalikan…', 'Kembali ke pengaturan .env.');
  });

  load().catch(() => setStatus('Gagal memuat pengaturan model.', 'err'));
  setInterval(() => { if (!document.hidden && !busy) load(false).catch(() => {}); }, 3000);
})();
