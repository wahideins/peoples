/* Sumber video: demo (kanvas), HLS (hls.js / HLS native Safari), atau MJPEG. */
(function () {
  const HLS_JS = 'https://cdn.jsdelivr.net/npm/hls.js@1.5.17/dist/hls.min.js';
  const RETRY_MS = 3000;

  let hls = null;
  let retryTimer = 0;
  let token = 0; // naik setiap start/stop agar callback lama diabaikan

  function loadHlsLib() {
    if (window.Hls) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = HLS_JS;
      s.onload = resolve;
      s.onerror = () => reject(new Error('Pustaka hls.js gagal dimuat (cek koneksi internet).'));
      document.head.append(s);
    });
  }

  function stop(els) {
    token++;
    clearTimeout(retryTimer);
    if (hls) { hls.destroy(); hls = null; }
    els.video.onplaying = null;
    els.video.pause();
    els.video.removeAttribute('src');
    els.video.load();
    els.mjpeg.onload = els.mjpeg.onerror = null;
    els.mjpeg.removeAttribute('src');
  }

  function startMjpeg(cam, els, onStatus, my, attempt) {
    const sep = cam.url.includes('?') ? '&' : '?';
    const done = () => { if (my === token) onStatus('live'); };
    els.mjpeg.onload = done;
    els.mjpeg.onerror = () => {
      if (my !== token) return;
      onStatus('error', 'Stream MJPEG tidak dapat dibuka. Mencoba lagi…');
      retryTimer = setTimeout(() => {
        if (my === token) startMjpeg(cam, els, onStatus, my, attempt + 1);
      }, RETRY_MS + 2000);
    };
    // Sebagian browser tidak memicu "load" untuk stream multipart; anggap tersambung jika tak ada error.
    setTimeout(done, 4000);
    els.mjpeg.src = attempt ? cam.url + sep + '_=' + Date.now() : cam.url;
  }

  function startHls(cam, els, onStatus, my) {
    loadHlsLib().then(() => {
      if (my !== token) return;
      els.video.onplaying = () => { if (my === token) onStatus('live'); };

      if (window.Hls && Hls.isSupported()) {
        hls = new Hls({ liveSyncDurationCount: 3, maxBufferLength: 10, backBufferLength: 10 });
        hls.loadSource(cam.url);
        hls.attachMedia(els.video);
        hls.on(Hls.Events.MANIFEST_PARSED, () => els.video.play().catch(() => {}));
        hls.on(Hls.Events.ERROR, (_evt, data) => {
          if (!data.fatal || my !== token) return;
          if (data.type === Hls.ErrorTypes.NETWORK_ERROR) {
            onStatus('connecting', 'Stream belum tersedia atau terputus. Mencoba lagi…');
            retryTimer = setTimeout(() => {
              if (my !== token || !hls) return;
              if (data.details === Hls.ErrorDetails.MANIFEST_LOAD_ERROR) hls.loadSource(cam.url);
              else hls.startLoad();
            }, RETRY_MS);
          } else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) {
            hls.recoverMediaError();
          } else {
            onStatus('error', 'Stream tidak dapat diputar.');
          }
        });
      } else if (els.video.canPlayType('application/vnd.apple.mpegurl')) {
        els.video.src = cam.url; // Safari/iOS memutar HLS secara native
        els.video.play().catch(() => {});
      } else {
        onStatus('error', 'Browser ini tidak mendukung HLS.');
      }
    }).catch((err) => { if (my === token) onStatus('error', err.message); });
  }

  /** Mulai memutar `cam` ({mode, url}). onStatus(status, pesan?) dengan status connecting|live|error. */
  function start(cam, els, onStatus) {
    stop(els);
    const my = token;
    els.video.hidden = cam.mode !== 'hls';
    els.mjpeg.hidden = cam.mode !== 'mjpeg';
    els.scene.hidden = cam.mode !== 'demo';

    if (cam.mode === 'demo') return onStatus('live');
    if (!cam.url) return onStatus('error', 'URL stream belum diatur di settings.CAMERAS.');

    onStatus('connecting', 'Menghubungkan ke stream…');
    if (cam.mode === 'mjpeg') startMjpeg(cam, els, onStatus, my, 0);
    else startHls(cam, els, onStatus, my);
  }

  /** Latensi pemutar HLS dari tepi live (detik), atau null bila belum diketahui. */
  function latency() {
    return hls && Number.isFinite(hls.latency) ? hls.latency : null;
  }

  window.PS = window.PS || {};
  window.PS.live = window.PS.live || {};
  window.PS.live.player = { start, stop, latency };
})();
