# PeopleSense — Dashboard Analitik Pengunjung (front-end)

Dashboard Django (tahap front-end saja) untuk analitik berbasis kamera. Data saat ini **simulasi**.

## Fitur

| Fitur | Lokasi UI | Endpoint |
|---|---|---|
| Pengunjung masuk/keluar, jumlah di dalam | KPI + grafik batang per jam/hari | `/api/summary/`, `/api/traffic/` |
| Demografi perkiraan (gender, usia) | Donat + batang bertumpuk | `/api/demographics/` |
| Panjang antrean & waktu tunggu | Kartu per lajur + riwayat 30 menit | `/api/queue/` |
| Dwell time per zona | Grafik + tabel (rata-rata, median, P90) | `/api/dwell/` |
| Heatmap pergerakan lantai | Canvas di atas denah zona | `/api/heatmap/` |

Pemilih periode "Hari ini / 7 hari" mengirim `?period=today|7d`. KPI, antrean, dan heatmap diperbarui tiap 5 detik; grafik lain tiap 30 detik.

## Menjalankan

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# Windows: copy .env.example .env  |  Linux/macOS: cp .env.example .env
python manage.py runserver
```

Buka http://127.0.0.1:8000/. Grafik memakai Chart.js dari CDN, jadi perlu koneksi internet.


## Konfigurasi melalui `.env`

Seluruh pengaturan Django pada `config/settings.py` dibaca dari `.env`. Salin `.env.example` menjadi `.env`, lalu ubah nilai yang diperlukan. Jangan unggah `.env` ke Git karena dapat berisi secret key dan kata sandi. Untuk daftar aplikasi, middleware, template, atau database kompleks tersedia variabel JSON `DJANGO_INSTALLED_APPS`, `DJANGO_MIDDLEWARE`, `DJANGO_TEMPLATES`, dan `DJANGO_DATABASES`.

## Struktur

```
peoplesense/
├── manage.py
├── config/                      # settings, urls, wsgi
└── dashboard/
    ├── urls.py  views.py        # halaman + endpoint JSON
    ├── services/mock_data.py    # data simulasi (ganti dengan data nyata nanti)
    ├── templates/dashboard/
    │   ├── base.html  index.html
    │   └── partials/            # _header, _kpi, _traffic, _demographics, _queue, _dwell, _heatmap
    └── static/dashboard/
        ├── css/dashboard.css
        └── js/                  # api.js, charts.js, heatmap.js, main.js
```

## Menyambung ke backend nyata

1. Ganti isi fungsi di `views.py` agar membaca database/hasil pipeline (YOLO + tracker) alih-alih `mock_data`.
2. Pertahankan bentuk JSON yang sama (lihat `services/mock_data.py`), maka front-end tidak perlu diubah.
3. Denah zona ada di `ZONES` (koordinat 0–1). Sesuaikan dengan layout lantai dan posisi kamera sebenarnya.
4. Heatmap: kirim grid `rows × cols` (`values` 0–1, urut baris demi baris), umumnya dari akumulasi titik kaki orang yang dipetakan ke denah lewat homography.

## Catatan privasi

Estimasi gender/usia bersifat perkiraan agregat dan bisa keliru. Simpan hanya angka agregat (bukan wajah atau identitas), beri pemberitahuan di lokasi, dan pastikan sesuai UU PDP serta kebijakan internal.

## Tampilan kamera langsung di dashboard (Milestone 2.2)

Dashboard sekarang menyediakan video MJPEG di bagian atas halaman, lengkap dengan kotak deteksi, ID tracking, status kamera, jumlah orang terpantau, FPS, dan latensi.

1. Pastikan dependensi terpasang: `pip install -r requirements.txt` dan `pip install -r requirements-vision.txt`.
2. Isi `PS_RTSP_URL` pada `.env` dengan alamat RTSP kamera yang benar. Untuk uji video lokal, gunakan `PS_SOURCE=file` dan isi `PS_VIDEO_FILE`.
3. Jalankan Django dari folder proyek: `python manage.py runserver`, lalu buka dashboard.
4. Dashboard memulai proses kamera saat halaman dibuka. Tidak perlu menjalankan `python -m vision.runner` bersamaan karena keduanya akan membuka sumber kamera masing-masing.

Catatan: worker kamera berjalan di dalam proses Django dan menyimpan frame terbaru untuk dikirim ke browser. Untuk tahap ini gunakan satu proses/worker Django (misalnya `runserver` atau satu worker aplikasi); konfigurasi multi-worker memerlukan pemisahan layanan kamera agar tidak membuka kamera berulang kali. Data analitik dashboard lainnya masih memakai data simulasi.
