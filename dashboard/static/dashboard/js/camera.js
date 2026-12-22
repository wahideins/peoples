
(() => {
  const feed = document.getElementById('camera-feed');
  if (!feed) return;

  const app = document.getElementById('app');
  const status = document.getElementById('camera-status');
  const statusText = status?.querySelector('span');
  const placeholder = document.getElementById('camera-placeholder');
  const message = document.getElementById('camera-message');

  const statusUrl =
    app?.dataset.urlCameraStatus || '/api/camera-status/';

  const fields = {
    people: document.getElementById('camera-people'),
    fps: document.getElementById('camera-fps'),
    camera_fps: document.getElementById('camera-source-fps'),
    latency_ms: document.getElementById('camera-latency')
  };

  // Sembunyikan tulisan menunggu ketika gambar kamera sudah tersedia.
  const hidePlaceholder = () => {
    if (placeholder) {
      placeholder.hidden = true;
      placeholder.style.display = 'none';
    }
  };

  // Tampilkan pesan jika kamera belum tersedia atau mengalami masalah.
  const showPlaceholder = (text) => {
    if (!placeholder) return;

    placeholder.textContent = text;
    placeholder.hidden = false;
    placeholder.style.display = 'flex';
  };

  // MJPEG dapat tidak memicu event load secara konsisten.
  // Karena itu, status kamera juga digunakan untuk menyembunyikan placeholder.
  feed.addEventListener('load', hidePlaceholder);

  feed.addEventListener('error', () => {
    showPlaceholder(
      'Video belum tersedia. Periksa koneksi kamera dan muat ulang halaman.'
    );
  });

  const poll = async () => {
    try {
      const response = await fetch(statusUrl, {
        cache: 'no-store'
      });

      if (!response.ok) {
        throw new Error('Status kamera tidak dapat dibaca.');
      }

      const data = await response.json();

      const connected = data.status === 'connected';
      const failed = data.status === 'error';

      // Perbarui status koneksi kamera.
      status?.classList.toggle('is-connected', connected);
      status?.classList.toggle('is-error', failed);

      if (statusText) {
        statusText.textContent = connected
          ? 'Terhubung'
          : failed
            ? 'Terjadi masalah'
            : data.status === 'reconnecting'
              ? 'Menyambungkan ulang'
              : 'Menghubungkan...';
      }

      // Perbarui informasi kamera.
      if (fields.people) {
        fields.people.textContent = data.people ?? '—';
      }

      if (fields.fps) {
        fields.fps.textContent = data.fps ?? '—';
      }

      if (fields.camera_fps) {
        fields.camera_fps.textContent = data.camera_fps ?? '—';
      }

      if (fields.latency_ms) {
        fields.latency_ms.textContent =
          data.latency_ms == null ? '—' : `${data.latency_ms} ms`;
      }

      // Perbarui keterangan kamera.
      if (message) {
        message.textContent =
          data.message ||
          (connected
            ? 'Deteksi dan tracking berjalan pada aliran kamera.'
            : 'Menunggu kamera mengirim gambar. Pastikan PS_RTSP_URL pada .env benar.');
      }

      // Hilangkan placeholder jika kamera sudah terhubung.
      if (connected) {
        hidePlaceholder();
      } else if (failed) {
        showPlaceholder(
          data.message ||
          'Kamera mengalami masalah. Periksa koneksi dan konfigurasi kamera.'
        );
      }

    } catch (error) {
      status?.classList.remove('is-connected');

      if (statusText) {
        statusText.textContent = 'Tidak tersedia';
      }

      if (message) {
        message.textContent = error.message;
      }
    }
  };

  // Periksa status saat halaman pertama kali dibuka.
  poll();

  // Periksa kembali setiap 3 detik.
  window.setInterval(poll, 3000);
})();
