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
| Video langsung + hasil deteksi | Panel paling atas: kotak, ID, jejak, zona, garis hitung, tabel dan feed kejadian | `/api/live/config/`, `/api/live/`, `/hls/` |

Pemilih periode "Hari ini / 7 hari" mengirim `?period=today|7d`. KPI, antrean, dan heatmap diperbarui tiap 5 detik; grafik lain tiap 30 detik.

## Menjalankan

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
# isi DJANGO_SECRET_KEY di .env: python -c "import secrets; print(secrets.token_urlsafe(50))"
python manage.py runserver
```

## Konfigurasi (.env)

Semua pengaturan per-lingkungan di `config/settings.py` dibaca dari `.env` (contoh lengkap dengan komentar: `.env.example`). Pemuatnya ada di `config/env.py` dan tidak butuh paket tambahan.

| Variabel | Fungsi | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | kunci rahasia, **wajib** | – |
| `DJANGO_DEBUG` | `true`/`false` | `false` |
| `DJANGO_ALLOWED_HOSTS` | daftar host, dipisah koma | kosong |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | origin HTTPS/tunnel, dipisah koma | kosong |
| `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | database | SQLite `db.sqlite3` |
| `DJANGO_LANGUAGE_CODE`, `DJANGO_TIME_ZONE`, `DJANGO_USE_I18N`, `DJANGO_USE_TZ` | lokal | `id`, `Asia/Jakarta`, `true`, `true` |
| `DJANGO_STATIC_URL` | URL file statis | `static/` |
| `PS_CAMERA_NAME`, `PS_STREAM_MODE`, `PS_STREAM_URL` | satu kamera (`demo`/`hls`/`mjpeg`) | demo |
| `PS_CAMERAS` | banyak kamera, satu baris JSON; menggantikan tiga variabel di atas | – |
| `PS_HLS_ROOT` | folder keluaran HLS | `hls` |

Variabel yang sudah diset di lingkungan proses (mis. `$env:DJANGO_DEBUG="false"`) menimpa isi `.env`. Nilai salah (boolean tidak valid, JSON rusak, `DJANGO_SECRET_KEY` kosong) langsung menghasilkan pesan galat yang jelas saat server dimulai. Struktur aplikasi (`INSTALLED_APPS`, `MIDDLEWARE`, `TEMPLATES`, dst.) tetap di kode. Di Windows, sunting `.env` dengan editor teks, jangan dengan `echo >` di PowerShell (menghasilkan UTF-16).

Buka http://127.0.0.1:8000/. Grafik memakai Chart.js dari CDN, jadi perlu koneksi internet. Panel video langsung langsung berjalan dalam mode demo tanpa kamera.

## Struktur

```
peoplesense/
├── manage.py
├── .env.example                 # salin menjadi .env (tidak di-commit)
├── config/                      # settings (dibaca dari .env), env.py (pemuat), urls, wsgi
└── dashboard/
    ├── urls.py  views.py        # halaman + endpoint JSON
    ├── live_views.py            # konfigurasi kamera, deteksi live, penyaji berkas HLS
    ├── services/
    │   ├── mock_data.py         # data simulasi dashboard (ganti dengan data nyata nanti)
    │   ├── live_sim.py          # simulasi deteksi + tracking untuk mode demo
    │   └── detections.py        # titik sambung ke pipeline deteksi nyata
    ├── templates/dashboard/
    │   ├── base.html  index.html
    │   └── partials/            # _live, _header, _kpi, _traffic, _demographics, _queue, _dwell, _heatmap
    └── static/dashboard/
        ├── css/                 # dashboard.css, live.css
        └── js/
            ├── api.js  charts.js  heatmap.js  main.js
            └── live/            # buffer, player, scene, overlay, panel, controller
hls/                             # keluaran ffmpeg/MediaMTX, disajikan di /hls/
```

## Video langsung & hasil deteksi

Panel ini punya tiga mode sumber video, diatur di `settings.CAMERAS`:

| Mode | Isi | Keterangan |
|---|---|---|
| `demo` | adegan simulasi di kanvas + deteksi simulasi | langsung jalan tanpa kamera; lengkap dengan kotak, ID, jejak, hitungan masuk/keluar |
| `hls` | alamat `.m3u8` | disarankan untuk kamera sungguhan; pemutar hls.js dimuat otomatis dari CDN hanya di mode ini (Safari memutar HLS secara native) |
| `mjpeg` | alamat stream MJPEG | latensi rendah, tetapi boros bandwidth |

Browser **tidak bisa memutar RTSP**, jadi RTSP kamera harus dikonversi dulu ke HLS (atau MJPEG). Contoh dengan ffmpeg (satu baris, PowerShell/bash), kamera H.264:

```
ffmpeg -rtsp_transport tcp -i "rtsp://USER:PASS@192.168.1.10:554/stream1" -c:v copy -an -f hls -hls_time 1 -hls_list_size 6 -hls_flags delete_segments+program_date_time hls/cam1/index.m3u8
```

Buat folder `hls/cam1` dulu. Jika kamera H.265, ganti `-c:v copy` dengan `-c:v libx264 -preset veryfast -tune zerolatency -g 25 -sc_threshold 0`. Untuk `copy`, atur GOP kamera sekitar 1 detik agar segmen pendek. Alternatif yang lebih praktis: MediaMTX atau go2rtc. Lalu isi `.env`:

```
PS_STREAM_MODE=hls
PS_STREAM_URL=/hls/cam1/index.m3u8
```

Kata sandi RTSP tetap di server (perintah ffmpeg/gateway); browser hanya menerima alamat HLS/MJPEG. Lebih dari satu kamera: isi `PS_CAMERAS` di `.env`, pemilih kamera muncul otomatis.

### Sinkronisasi overlay dengan video

HLS tertunda beberapa detik, sedangkan hasil deteksi tiba lebih cepat. Front-end menyimpan frame deteksi dan menggambar overlay untuk waktu `sekarang - tunda`, dengan interpolasi di antara frame. Pada mode `hls`/`mjpeg` ada slider **Tunda overlay**; geser sampai kotak menempel pada orang di video (tombol **Auto** mengisi dari latensi hls.js). Nilainya diingat per kamera. Kejadian masuk/keluar di feed juga ditahan sampai waktunya, jadi tampil bersamaan dengan video.
Cara paling presisi: beri `ts` deteksi = waktu tangkap frame (jam server tersinkron NTP) dan cocokkan dengan `EXT-X-PROGRAM-DATE-TIME` HLS (sudah diaktifkan oleh `program_date_time` di perintah di atas).

### Status kamera nyata

Selama backend deteksi belum terhubung, kamera `hls`/`mjpeg` hanya menampilkan video dan pesan "Backend deteksi belum terhubung". Kotak palsu sengaja **tidak** digambar di atas video asli. Sambungkan di `services/detections.py::get_frame()`; zona dan garis hitung kamera itu dikembalikan oleh `get_config()` (hasil kalibrasi).

### Kontrak data live

`GET /api/live/config/?camera=<id>` (sekali saat memuat):

```json
{
  "cameras": [{"id": "cam1", "name": "Pintu Utama", "mode": "hls"}],
  "camera":  {"id": "cam1", "name": "Pintu Utama", "mode": "hls", "url": "/hls/cam1/index.m3u8"},
  "frame": {"w": 1280, "h": 720},
  "poll_ms": 250,
  "floor": [[x, y], [x, y], [x, y], [x, y]],
  "zones": [{"id": "retail", "name": "Area Retail", "polygon": [[x, y], ...]}],
  "line": {"p1": [x, y], "p2": [x, y], "label": "Garis hitung pintu", "in_direction": "up"}
}
```

`GET /api/live/?camera=<id>&since=<epoch>` (polling tiap `poll_ms`):

```json
{
  "ts": 1797563363.613,
  "source": "demo",
  "simulated": true,
  "fps": 25, "inference_ms": 37,
  "message": null,
  "detections": [{
    "id": 659, "bbox": [0.6047, 0.5659, 0.0623, 0.2771], "conf": 0.9,
    "gender": "pria", "age": "25–34", "zone": "checkout", "zone_name": "Kasir",
    "dwell_s": 10.0, "state": "moving"
  }],
  "events": [{"key": "360000055:in", "t": 1797563360.2, "type": "in", "id": 55, "gender": "pria", "age": "25–34"}]
}
```

- Semua koordinat dinormalisasi 0–1 terhadap frame; `bbox` = `[x, y, lebar, tinggi]` dari sudut kiri-atas. `floor` hanya dipakai adegan demo; untuk kamera nyata boleh `null`.
- `id` = ID track yang stabil (ByteTrack/DeepSORT). `gender`: `pria`/`wanita`. `type` kejadian: `in`, `out`, atau `zone` (dengan `zone_name`).
- `ts` dan `t` dalam epoch detik pada jam yang sama. `events` berisi kejadian dengan `since < t <= ts`; `key` harus unik agar tidak terhitung dua kali.
- Polling 4 kali per detik cukup untuk satu atau dua kamera. Untuk skala lebih besar, ganti ke WebSocket/SSE; cukup ubah `poll()` di `js/live/controller.js`.

## Menyambung ke backend nyata

1. Ganti isi fungsi di `views.py` agar membaca database/hasil pipeline (YOLO + tracker) alih-alih `mock_data`.
2. Pertahankan bentuk JSON yang sama (lihat `services/mock_data.py`), maka front-end tidak perlu diubah.
3. Denah zona ada di `ZONES` (koordinat 0–1). Sesuaikan dengan layout lantai dan posisi kamera sebenarnya.
4. Heatmap: kirim grid `rows × cols` (`values` 0–1, urut baris demi baris), umumnya dari akumulasi titik kaki orang yang dipetakan ke denah lewat homography.

## Catatan privasi

Estimasi gender/usia bersifat perkiraan agregat dan bisa keliru. Simpan hanya angka agregat (bukan wajah atau identitas), beri pemberitahuan di lokasi, dan pastikan sesuai UU PDP serta kebijakan internal.
