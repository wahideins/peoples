/* Orkestrasi panel live: konfigurasi kamera, polling deteksi, loop gambar, dan kontrol UI. */
(function () {
  const L = window.PS.live;
  const { api } = window.PS;
  const $ = (id) => document.getElementById(id);
  if (!$('lv')) return;

  const els = {
    stage: $('lv-stage'), video: $('lv-video'), mjpeg: $('lv-mjpeg'),
    scene: $('lv-scene'), overlay: $('lv-overlay'),
  };
  const sctx = els.scene.getContext('2d');
  const octx = els.overlay.getContext('2d');
  const buffer = new L.FrameBuffer();

  const BASE_DEFAULT = 0.6; // detik: ruang untuk interpolasi antar polling (server bisa menaikkan: cfg.base_delay)
  const TRAIL_SPAN = 3;     // detik
  const UI_EVERY_MS = 500;
  const MODE_LABEL = { demo: 'Video simulasi', rtsp: 'Kamera RTSP', m3u8: 'Stream m3u8 (dibaca server)', hls: 'Stream HLS', mjpeg: 'Stream MJPEG' };

  const store = {
    get(key, fallback) {
      try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); } catch (e) { return fallback; }
    },
    set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* abaikan */ }
    },
  };

  const flags = Object.assign({ boxes: true, labels: true, trails: true, zones: true, line: true }, store.get('ps.live.flags', {}));
  let streamState = null; // state pembaca RTSP di server (starting|running|error|stopped)
  const notes = { stream: null, player: null, detect: null, poll: null, size: null };

  let cfg = null, cam = null, pollToken = 0, lastEventTs = null, fails = 0, playerStatus = 'connecting';
  let delay = 0, lastUi = 0;
  let size = { w: 0, h: 0, dpr: 1 };
  let view = { x: 0, y: 0, w: 0, h: 0 };

  // ---------- status ----------
  function setBadge(state, text) {
    $('lv-badge').dataset.state = state;
    $('lv-badge-text').textContent = text;
  }

  function renderNotice() {
    const box = $('lv-notice');
    const msg = notes.stream || notes.player || notes.poll || notes.size || notes.detect;
    box.hidden = !msg;
    if (!msg) return;
    box.textContent = msg;
    box.dataset.tone = notes.stream || (notes.player && notes.playerTone === 'error') ? 'error' : 'warn';
  }

  // Kamera rtsp: status LIVE mengikuti pembaca RTSP di server (gambar "menghubungkan" juga tampil di <img>).
  function badgeForPlayer() {
    if (cam && cam.server && streamState) {
      if (streamState === 'running') setBadge('live', 'LIVE');
      else if (streamState === 'error' || streamState === 'stopped') setBadge('error', 'Offline');
      else setBadge('connecting', 'Menghubungkan');
      return;
    }
    if (playerStatus === 'live') setBadge(cam.mode === 'demo' ? 'demo' : 'live', cam.mode === 'demo' ? 'DEMO' : 'LIVE');
    else if (playerStatus === 'connecting') setBadge('connecting', 'Menghubungkan');
    else setBadge('error', 'Offline');
  }

  function onPlayerStatus(status, message) {
    playerStatus = status;
    if (!notes.stream) badgeForPlayer(); // galat relay di server lebih menentukan daripada status pemutar
    notes.player = status === 'live' ? null : message || null;
    notes.playerTone = status === 'error' ? 'error' : 'warn';
    renderNotice();
  }

  // ---------- ukuran kanvas ----------
  function layout() {
    const r = els.stage.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    [els.scene, els.overlay].forEach((c) => {
      c.width = Math.round(r.width * dpr);
      c.height = Math.round(r.height * dpr);
    });
    size = { w: r.width, h: r.height, dpr };
    const ar = cfg ? cfg.frame.w / cfg.frame.h : 16 / 9;
    let vw = r.width, vh = vw / ar;
    if (vh > r.height) { vh = r.height; vw = vh * ar; }
    view = { x: (r.width - vw) / 2, y: (r.height - vh) / 2, w: vw, h: vh };
  }
  new ResizeObserver(layout).observe(els.stage);

  // ---------- polling deteksi ----------
  async function poll(token) {
    if (token !== pollToken) return;
    if (document.hidden) { setTimeout(() => poll(token), 1000); return; }

    const sent = Date.now() / 1000;
    try {
      const params = { camera: cam.id };
      if (lastEventTs !== null) params.since = lastEventTs;
      const frame = await api.get('live', params);
      if (token !== pollToken) return;
      buffer.push(frame, sent, Date.now() / 1000);
      L.panel.queueEvents(frame.events || [], frame.ts);
      lastEventTs = frame.ts;
      fails = 0;
      notes.poll = null;
      if (frame.calibration) { cfg.line = frame.calibration.line; cfg.zones = frame.calibration.zones; }
      L.panel.zones(frame.source === 'model' ? (frame.zone_stats || []) : null);
      notes.detect = frame.message
        || (frame.source === 'model' && !cfg.line
          ? 'Belum ada garis hitung. Atur garis masuk/keluar dan zona lewat tombol Kalibrasi.' : null);

      // Status relay RTSP -> HLS di server (hanya ada untuk kamera bermode rtsp).
      const prevState = streamState;
      streamState = frame.stream ? frame.stream.state : null;
      notes.stream = frame.stream && frame.stream.state === 'error' ? frame.stream.error : null;
      notes.size = frame.stream && frame.stream.warning ? frame.stream.warning : null;
      if (streamState !== prevState) badgeForPlayer();
    } catch (err) {
      fails++;
      if (fails >= 3) notes.poll = 'Koneksi ke server deteksi terputus. Mencoba lagi…';
    }
    renderNotice();
    setTimeout(() => poll(token), fails >= 3 ? 2000 : cfg.poll_ms);
  }

  // ---------- loop gambar ----------
  function totalDelay() { return ((cfg && cfg.base_delay) || BASE_DEFAULT) + (cam.mode === 'demo' ? 0 : delay); }

  function uiTick(t, persons) {
    L.panel.releaseEvents(t);
    L.panel.update(persons);
    $('lv-clock').textContent = new Date(t * 1000).toLocaleString('id-ID');
    $('lv-count').textContent = persons.length + ' orang di frame';
    const last = buffer.last();
    const perf = $('lv-perf');
    if (last && last.fps) {
      perf.hidden = false;
      perf.textContent = `${last.simulated ? 'Simulasi · ' : ''}${last.fps} FPS` + (last.inference_ms != null ? ` · ${last.inference_ms} ms` : '');
    } else {
      perf.hidden = true;
    }
  }

  function draw(now) {
    requestAnimationFrame(draw);
    if (!cfg || !size.w) return;
    const t = buffer.serverNow() - totalDelay();
    const persons = buffer.sample(t).persons;

    if (cam.mode === 'demo') {
      sctx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
      sctx.fillStyle = '#000';
      sctx.fillRect(0, 0, size.w, size.h);
      sctx.save();
      sctx.translate(view.x, view.y);
      L.scene.render(sctx, view, persons, t);
      sctx.restore();
    }

    octx.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
    octx.clearRect(0, 0, size.w, size.h);
    // Video beranotasi: server sudah menggambar kotak/zona/garis di frame, jadi kanvas tidak dipakai.
    const annotated = !!cam.annotated;
    if (!annotated) {
      octx.save();
      octx.translate(view.x, view.y);
      L.overlay.render(octx, view, {
        cfg, flags, persons,
        trails: flags.boxes && flags.trails ? buffer.trails(t, TRAIL_SPAN) : null,
        selectedId: L.panel.selected(),
      });
      octx.restore();
    }

    if (now - lastUi >= UI_EVERY_MS) { lastUi = now; uiTick(t, persons); }
  }

  // ---------- kamera ----------
  async function loadCamera(id) {
    const token = ++pollToken;
    L.player.stop(els);
    buffer.clear();
    L.panel.reset();
    lastEventTs = null;
    fails = 0;
    streamState = null;
    Object.assign(notes, { stream: null, player: null, detect: null, poll: null, size: null });
    playerStatus = 'connecting';
    setBadge('connecting', 'Menghubungkan');

    let conf;
    try {
      conf = await api.get('liveConfig', id ? { camera: id } : {});
    } catch (err) {
      if (token !== pollToken) return;
      if (id) { // kamera tersimpan mungkin sudah dihapus dari settings; coba kamera default
        store.set('ps.live.camera', null);
        return loadCamera(null);
      }
      cam = cam || { id: '', mode: 'demo' };
      setBadge('error', 'Offline');
      notes.player = 'Tidak dapat memuat konfigurasi kamera dari server.';
      renderNotice();
      return;
    }
    if (token !== pollToken) return;

    cfg = conf;
    cam = conf.camera;
    $('lv-subtitle').textContent = `${cam.name} · ${MODE_LABEL[cam.mode] || cam.mode}`;
    els.stage.style.aspectRatio = `${cfg.frame.w} / ${cfg.frame.h}`;
    layout();
    L.scene.setup(cfg);

    const select = $('lv-camera');
    $('lv-camera-wrap').hidden = cfg.cameras.length < 2;
    select.replaceChildren(...cfg.cameras.map((c) => {
      const o = document.createElement('option');
      o.value = c.id; o.textContent = c.name;
      return o;
    }));
    select.value = cam.id;
    document.dispatchEvent(new CustomEvent('ps:camera-active', { detail: { camera: cam.id } }));

    delay = Number(store.get('ps.live.delay.' + cam.id, 0)) || 0;
    $('lv-delay').value = delay;
    showDelay();
    // Video beranotasi (kotak sudah di dalam gambar): tak ada overlay browser, jadi tak perlu tunda/lapisan.
    $('lv-sync').hidden = cam.mode === 'demo' || !!cam.annotated;
    document.querySelector('.lv__bar').hidden = !!cam.annotated;
    $('lv-delay-auto').hidden = (cam.playback || cam.mode) !== 'hls';

    const editable = document.getElementById('app').dataset.editable === 'true';
    $('lv-add-camera').disabled = !editable;
    $('lv-calibrate').hidden = !cam.server;
    $('lv-reconnect').hidden = !cam.server || !editable;
    $('lv-delete-camera').hidden = cam.source !== 'ui' || !editable;
    L.panel.zones(null);
    // Tanda Owner/Staff hanya untuk kamera yang dideteksi server (bukan video simulasi) dan bila pengaturan tidak dikunci.
    L.panel.setTagger(cam.server && cam.annotated && editable ? sendTag : null);
    L.player.start(cam, els, onPlayerStatus);
    poll(token);
  }

  // ---------- kontrol ----------
  function showDelay() {
    $('lv-delay-out').textContent = delay.toFixed(1).replace('.', ',') + ' dtk';
  }

  document.querySelectorAll('.lv__toggle input').forEach((input) => {
    input.checked = !!flags[input.dataset.flag];
    input.addEventListener('change', () => {
      flags[input.dataset.flag] = input.checked;
      store.set('ps.live.flags', flags);
    });
  });

  $('lv-delay').addEventListener('input', (e) => {
    delay = Number(e.target.value);
    showDelay();
    store.set('ps.live.delay.' + cam.id, delay);
  });

  $('lv-delay-auto').addEventListener('click', () => {
    const lat = L.player.latency();
    if (lat === null) {
      notes.player = null;
      $('lv-notice').hidden = false;
      $('lv-notice').dataset.tone = 'warn';
      $('lv-notice').textContent = 'Latensi pemutar belum diketahui. Atur slider secara manual.';
      setTimeout(renderNotice, 3000);
      return;
    }
    delay = Math.min(15, Math.round((lat + 1.5) * 2) / 2); // +1,5 dtk: jeda encode ffmpeg
    $('lv-delay').value = delay;
    showDelay();
    store.set('ps.live.delay.' + cam.id, delay);
  });

  document.addEventListener('ps:camera-select', (e) => {
    const id = e.detail && e.detail.camera;
    if (!id || (cam && cam.id === id)) return;
    store.set('ps.live.camera', id);
    loadCamera(id);
  });

  $('lv-camera').addEventListener('change', (e) => {
    store.set('ps.live.camera', e.target.value);
    loadCamera(e.target.value);
  });

  // ---------- kelola kamera (dialog) ----------
  const appEl = document.getElementById('app');
  const csrf = () => decodeURIComponent((document.cookie.split('; ').find((c) => c.startsWith('csrftoken=')) || '').split('=')[1] || '');
  async function sendTag(id, role, label) {
    const cur = cam;
    try {
      const res = await fetch(appEl.dataset.urlTag.replace('__ID__', encodeURIComponent(cur.id)), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': csrf() },
        body: JSON.stringify({ id, role, label }),
      });
      if (!res.ok) { const d = await res.json().catch(() => ({})); $('lv-tag-status').textContent = d.error || 'Gagal menyimpan peran.'; }
      else $('lv-tag-status').textContent = '';
    } catch (e) { $('lv-tag-status').textContent = 'Gagal menghubungi server.'; }
  }
  const camUrl = (key) => appEl.dataset[key].replace('__ID__', encodeURIComponent(cam.id));
  async function post(method, url) {
    const res = await fetch(url, { method, headers: { Accept: 'application/json', 'X-CSRFToken': csrf() } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || 'HTTP ' + res.status);
    return data;
  }
  $('lv-add-camera').addEventListener('click', () => document.dispatchEvent(new CustomEvent('ps:camera-form-open', { detail: {} })));
  $('lv-calibrate').addEventListener('click', () => document.dispatchEvent(new CustomEvent('ps:zone-editor-open', { detail: { camera: cam.id } })));
  $('lv-reconnect').addEventListener('click', async (e) => {
    e.currentTarget.disabled = true;
    try { await post('POST', camUrl('urlCameraReconnect')); } catch (err) { window.alert('Gagal menyambung ulang: ' + err.message); }
    setTimeout(() => { $('lv-reconnect').disabled = false; }, 2000);
  });
  $('lv-delete-camera').addEventListener('click', async () => {
    if (!window.confirm(`Hapus kamera "${cam.name}"? Data hitungannya ikut dihapus; berkas zona tetap tersimpan.`)) return;
    try { await post('DELETE', camUrl('urlCameraDetail')); } catch (err) { window.alert('Gagal menghapus: ' + err.message); return; }
    store.set('ps.live.camera', null);
    location.reload();
  });
  // Kamera ditambah/diubah lewat dialog: muat ulang halaman dengan kamera itu terpilih.
  document.addEventListener('ps:cameras-changed', (e) => {
    if (document.getElementById('zone-dialog').open) return;
    if (e.detail && e.detail.camera) store.set('ps.live.camera', e.detail.camera);
    location.reload();
  });

  $('lv-fullscreen').addEventListener('click', () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (els.stage.requestFullscreen) els.stage.requestFullscreen();
  });

  requestAnimationFrame(draw);
  loadCamera(store.get('ps.live.camera', null));
})();
