/* Halaman Pengaturan: kelola daftar kamera (tambah, ubah, hapus, uji koneksi).
 * URL RTSP dan kata sandi hanya dikirim ke server; daftar dari server berisi alamat tanpa kredensial. */
(function () {
  const root = document.getElementById('app');
  const $ = (id) => document.getElementById(id);
  const cookie = (n) => (document.cookie.split('; ').find((c) => c.startsWith(n + '=')) || '').split('=')[1] || '';
  const detailUrl = (id) => root.dataset.urlCameraDetail.replace('__ID__', encodeURIComponent(id));
  const MODE_TEXT = {
    rtsp: { label: 'Alamat RTSP', ph: 'rtsp://192.168.1.10:554/Streaming/Channels/101', hint: 'Isi username dan kata sandi di kolom terpisah; karakter khusus seperti @ aman. Hikvision: /Streaming/Channels/101 (utama) atau /102 (sub-stream, lebih ringan).' },
    m3u8: { label: 'Alamat m3u8 (playlist HLS)', ph: 'https://contoh.com/live/index.m3u8', hint: 'Server yang membuka playlist ini (bukan browser), jadi bisa dideteksi dan diberi zona seperti RTSP. Token di query (?token=…) aman: tidak dikirim ke browser. Login boleh diisi di kolom terpisah.' },
    mjpeg: { label: 'Alamat MJPEG', ph: 'http://192.168.1.50:8081/video', hint: 'Alamat dibuka langsung oleh browser, jadi jangan memuat kata sandi.' },
    hls: { label: 'Alamat HLS', ph: '/hls/cam2/index.m3u8', hint: 'Alamat http(s):// atau /hls/… (folder hls/ di server). Dibuka langsung oleh browser.' },
    demo: { label: '', ph: '', hint: 'Mode demo memutar simulasi tanpa kamera.' },
  };

  const st = { cameras: [], editable: true, editing: null, busy: false, defaults: {} };
  const SFIELDS = { max_width: 'cam-s-max-width', min_width: 'cam-s-min-width', max_fps: 'cam-s-max-fps', jpeg_quality: 'cam-s-quality', transport: 'cam-s-transport', detect_fps: 'cam-s-detect-fps' };
  const dlg = $('camera-dialog');           // ada di halaman Stream; di Pengaturan formnya tampil di kartu
  const hasTable = !!$('cam-table');

  function setStatus(text, kind) { const el = $('cam-status'); el.textContent = text || ''; el.className = 'st__status' + (kind ? ' st__status--' + kind : ''); }

  async function call(method, url, body) {
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': decodeURIComponent(cookie('csrftoken')) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || 'HTTP ' + res.status);
    return data;
  }

  function td(text, cls) { const c = document.createElement('td'); if (cls) c.className = cls; c.textContent = text; return c; }

  function render() {
    if (!hasTable) return;
    $('cam-locked').hidden = st.editable;
    $('cam-add').disabled = !st.editable;
    const rows = st.cameras.map((c) => {
      const tr = document.createElement('tr');
      const addr = c.mode === 'demo' ? '–' : (c.address || '–') + (c.has_credentials ? '  (dengan login)' : '');
      tr.append(td(c.name), td(c.mode), td(addr, 'cam__addr'), td(c.server ? (c.detect ? 'Aktif' : 'Mati') : '–'), td(c.source === 'env' ? 'dari .env' : 'Pengaturan'));
      const act = document.createElement('td'); const box = document.createElement('div'); box.className = 'cam__actions';
      if (c.source === 'ui') {
        const edit = document.createElement('button'); edit.type = 'button'; edit.className = 'lv__btn lv__btn--sm'; edit.textContent = 'Ubah'; edit.disabled = !st.editable;
        edit.addEventListener('click', () => openForm(c));
        const del = document.createElement('button'); del.type = 'button'; del.className = 'lv__btn lv__btn--sm'; del.textContent = 'Hapus'; del.disabled = !st.editable;
        del.addEventListener('click', () => remove(c));
        box.append(edit, del);
      }
      act.append(box); tr.append(act); return tr;
    });
    $('cam-table').querySelector('tbody').replaceChildren(...rows);
  }

  async function refresh() {
    try {
      const res = await fetch(root.dataset.urlCameras, { headers: { Accept: 'application/json' } });
      const data = await res.json();
      st.cameras = data.cameras; st.defaults = data.stream_defaults || {}; st.editable = !!data.editable && root.dataset.editable === 'true';
    } catch (e) { /* biarkan daftar lama */ }
    render();
  }

  function syncMode() {
    const mode = $('cam-mode').value, t = MODE_TEXT[mode];
    const rtsp = mode === 'rtsp' || mode === 'm3u8', demo = mode === 'demo';
    $('cam-url-wrap').hidden = demo; $('cam-user-wrap').hidden = !rtsp; $('cam-pass-wrap').hidden = !rtsp; $('cam-detect-wrap').hidden = !rtsp;
    $('cam-stream-wrap').hidden = !rtsp; $('cam-s-transport-wrap').hidden = mode !== 'rtsp'; $('cam-s-detect-fps-wrap').hidden = !rtsp;
    $('cam-url-label').textContent = t.label; $('cam-url').placeholder = t.ph; $('cam-hint').textContent = t.hint;
    $('cam-test').hidden = demo;
  }

  function openForm(cam) {
    st.editing = cam || null;
    $('cam-form').hidden = false;
    if (dlg && !dlg.open) dlg.showModal();
    if (dlg) $('camera-dialog-title').textContent = cam ? 'Ubah kamera' : 'Tambah kamera';
    $('cam-form-title').textContent = cam ? 'Ubah kamera: ' + cam.name : 'Kamera baru';
    $('cam-name').value = cam ? cam.name : '';
    $('cam-mode').value = cam ? cam.mode : 'rtsp';
    // Alamat lama ditampilkan tanpa kredensial. Dikosongkan berarti "pakai yang tersimpan".
    $('cam-url').value = '';
    $('cam-user').value = ''; $('cam-pass').value = '';
    $('cam-detect').checked = cam ? !!cam.detect : false;
    const ov = (cam && cam.stream) || {};
    Object.keys(SFIELDS).forEach((k) => {
      const el = $(SFIELDS[k]);
      el.value = ov[k] === undefined ? '' : String(ov[k]);
      if (k !== 'transport') el.placeholder = st.defaults[k] === undefined ? '' : String(st.defaults[k]);
    });
    $('cam-stream-wrap').open = Object.keys(ov).length > 0;
    syncMode();
    if (cam && cam.mode !== 'demo') $('cam-url').placeholder = (cam.address || '') + '  (kosongkan untuk tidak mengubah)';
    if (cam && cam.has_credentials) $('cam-user').placeholder = 'kosongkan untuk tidak mengubah login';
    setStatus('');
    $('cam-name').focus();
  }

  function closeForm() { if (dlg && dlg.open) dlg.close(); $('cam-form').hidden = true; st.editing = null; $('cam-pass').value = ''; setStatus(''); }

  function streamPayload() {
    const out = {};
    Object.keys(SFIELDS).forEach((k) => { const v = $(SFIELDS[k]).value.trim(); if (v !== '') out[k] = v; });
    return out;
  }

  function payload() {
    return {
      id: st.editing ? st.editing.id : undefined,
      name: $('cam-name').value, mode: $('cam-mode').value, url: $('cam-url').value.trim(),
      username: $('cam-user').value, password: $('cam-pass').value, detect: $('cam-detect').checked,
      stream: streamPayload(),
    };
  }

  function busy(on) { st.busy = on; ['cam-save', 'cam-test', 'cam-cancel'].forEach((i) => { $(i).disabled = on; }); }

  async function save(e) {
    e.preventDefault();
    if (st.busy) return;
    busy(true); setStatus('Menyimpan…');
    try {
      const data = st.editing ? await call('POST', detailUrl(st.editing.id), payload()) : await call('POST', root.dataset.urlCameras, payload());
      st.cameras = data.cameras; st.editable = !!data.editable;
      closeForm(); render();
      document.dispatchEvent(new CustomEvent('ps:cameras-changed', { detail: { focus: data.camera && data.camera.server ? data.camera.id : null, camera: data.camera ? data.camera.id : null } }));
    } catch (err) { setStatus('Gagal: ' + err.message, 'err'); }
    finally { busy(false); }
  }

  async function test() {
    if (st.busy) return;
    busy(true); setStatus('Menguji koneksi… (sampai ±15 detik)');
    try {
      const body = payload();
      const data = await call('POST', root.dataset.urlCameraTest, body);
      setStatus(data.message, data.ok ? 'ok' : 'err');
    } catch (err) { setStatus('Gagal: ' + err.message, 'err'); }
    finally { busy(false); }
  }

  async function remove(cam) {
    if (!window.confirm(`Hapus kamera "${cam.name}"? Zona yang sudah disimpan tidak ikut terhapus.`)) return;
    try {
      const data = await call('DELETE', detailUrl(cam.id));
      st.cameras = data.cameras; render();
      document.dispatchEvent(new CustomEvent('ps:cameras-changed', { detail: { removed: cam.id } }));
    } catch (err) { window.alert('Gagal menghapus: ' + err.message); }
  }

  if ($('cam-add')) $('cam-add').addEventListener('click', () => openForm(null));
  // Halaman Stream: tombol di toolbar membuka dialog (tambah / ubah kamera aktif).
  document.addEventListener('ps:camera-form-open', (e) => openForm((e.detail && e.detail.camera) || null));
  if (dlg) dlg.addEventListener('close', () => { $('cam-form').hidden = true; $('cam-pass').value = ''; });
  $('cam-cancel').addEventListener('click', closeForm);
  $('cam-mode').addEventListener('change', syncMode);
  $('cam-form').addEventListener('submit', save);
  $('cam-test').addEventListener('click', test);
  refresh();
  window.PS = window.PS || {};
  window.PS.camerasReady = true;
})();
