(() => {
  const feed = document.getElementById('camera-feed');
  if (!feed) return;
  const app = document.getElementById('app');
  const statusUrl = app?.dataset.urlCameraStatus || '/api/camera-status/';
  const status = document.getElementById('camera-status');
  const statusText = status.querySelector('span');
  const placeholder = document.getElementById('camera-placeholder');
  const message = document.getElementById('camera-message');
  const fields = {
    people: document.getElementById('camera-people'),
    fps: document.getElementById('camera-fps'),
    camera_fps: document.getElementById('camera-source-fps'),
    latency_ms: document.getElementById('camera-latency')
  };
  feed.addEventListener('load', () => { placeholder.hidden = true; });
  feed.addEventListener('error', () => { placeholder.hidden = false; placeholder.textContent = 'Video belum tersedia. Periksa koneksi kamera dan muat ulang halaman.'; });
  const poll = async () => {
    try {
      const response = await fetch(statusUrl, {cache: 'no-store'});
      if (!response.ok) throw new Error('Status kamera tidak dapat dibaca.');
      const data = await response.json();
      const connected = data.status === 'connected';
      status.classList.toggle('is-connected', connected);
      status.classList.toggle('is-error', data.status === 'error');
      statusText.textContent = connected ? 'Terhubung' : data.status === 'error' ? 'Terjadi masalah' : data.status === 'reconnecting' ? 'Menyambungkan ulang' : 'Menghubungkan...';
      fields.people.textContent = data.people ?? '—';
      fields.fps.textContent = data.fps ?? '—';
      fields.camera_fps.textContent = data.camera_fps ?? '—';
      fields.latency_ms.textContent = data.latency_ms == null ? '—' : `${data.latency_ms} ms`;
      message.textContent = data.message || (connected ? 'Deteksi dan tracking berjalan pada aliran kamera.' : 'Menunggu kamera mengirim gambar. Pastikan PS_RTSP_URL pada .env benar.');
      if (!connected && data.status === 'error') placeholder.hidden = false;
    } catch (error) {
      status.classList.remove('is-connected');
      statusText.textContent = 'Tidak tersedia';
      message.textContent = error.message;
    }
  };
  poll();
  window.setInterval(poll, 3000);
})();
