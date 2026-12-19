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
| `PS_CAMERA_NAME`, `PS_STREAM_MODE`, `PS_STREAM_URL`, `PS_RTSP_URL` | satu kamera; mode `demo`/`rtsp`/`hls`/`mjpeg` (`PS_RTSP_URL` untuk rtsp, `PS_STREAM_URL` untuk hls/mjpeg) | demo |
| `PS_CAMERAS` | banyak kamera (campur mode bebas), satu baris JSON; menggantikan empat variabel di atas | – |
| `PS_FFMPEG_PATH` | lokasi ffmpeg (mode rtsp) | `ffmpeg` |
| `PS_RTSP_TRANSPORT` | `tcp` atau `udp` | `tcp` |
| `PS_RTSP_CODEC` | `copy` (H.264 apa adanya) atau `libx264` (encode ulang, wajib untuk H.265) | `copy` |
| `PS_RTSP_IDLE_SECONDS` | ffmpeg dihentikan bila tak ada penonton sekian detik (0 = tidak pernah) | `60` |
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
    │   ├── rtsp_relay.py        # relay RTSP -> HLS (ffmpeg) untuk mode rtsp
    │   ├── detections.py        # memilih sumber deteksi (demo / worker model)
    │   └── detector_client.py   # klien HTTP ke worker deteksi
    ├── detector/                # worker: model.py (YOLO), capture.py, analytics.py, calibration.py, runner.py, server.py
    ├── management/commands/run_detector.py
    ├── templates/dashboard/
    │   ├── base.html  index.html
    │   └── partials/            # _live, _header, _kpi, _traffic, _demographics, _queue, _dwell, _heatmap
    └── static/dashboard/
        ├── css/                 # dashboard.css, live.css
        └── js/
            ├── api.js  charts.js  heatmap.js  main.js
            └── live/            # buffer, player, scene, overlay, panel, calibrate, controller
hls/                             # keluaran ffmpeg/MediaMTX, disajikan di /hls/
calibration/                     # <id-kamera>.json: garis hitung & zona
tests/                           # tes worker deteksi
```

## Video langsung & hasil deteksi

Panel ini mendukung empat mode sumber video, diatur per kamera di `.env`. Semuanya bisa dicampur dalam satu dashboard lewat `PS_CAMERAS`; pemilih kamera muncul otomatis bila ada lebih dari satu.

| Mode | Isi | Keterangan |
|---|---|---|
| `rtsp` | `rtsp://…` dari kamera | server menjalankan ffmpeg (RTSP → HLS) dan browser memutar HLS-nya; lihat bagian di bawah |
| `hls` | alamat `.m3u8` yang sudah ada | mis. dari MediaMTX/go2rtc atau ffmpeg yang Anda jalankan sendiri; pemutar hls.js dimuat dari CDN hanya di mode HLS/RTSP (Safari memutar HLS secara native) |
| `mjpeg` | alamat stream MJPEG | latensi rendah, tetapi boros bandwidth |
| `demo` | adegan simulasi di kanvas + deteksi simulasi | langsung jalan tanpa kamera; lengkap dengan kotak, ID, jejak, hitungan masuk/keluar |

### Kamera RTSP

Browser **tidak bisa memutar RTSP**, jadi untuk mode `rtsp` Django menjalankan ffmpeg sendiri (`services/rtsp_relay.py`). Cukup isi `.env`:

```
PS_STREAM_MODE=rtsp
PS_RTSP_URL=rtsp://USER:PASSWORD@192.168.1.10:554/stream1
# PS_RTSP_CODEC=copy        # kamera H.264 (ringan di CPU). Kamera H.265: libx264
```

Prasyarat: ffmpeg terpasang (Windows: `winget install Gyan.FFmpeg`, lalu buka terminal baru; atau isi `PS_FFMPEG_PATH` dengan path lengkap). Karakter khusus di kata sandi harus di-URL-encode (`@` → `%40`, `#` → `%23`). Path stream RTSP berbeda tiap merek (mis. `/stream1`, `/Streaming/Channels/101`, `/cam/realmonitor?channel=1&subtype=0`); cek di manual kamera, atau uji dulu di VLC.

Cara kerjanya:
- ffmpeg dijalankan saat dashboard dibuka dan dihentikan otomatis bila tidak ada yang menonton (`PS_RTSP_IDLE_SECONDS`), jadi tidak makan CPU saat dibiarkan.
- Bila ffmpeg mati atau stream macet, dijalankan ulang otomatis dengan jeda 3 detik.
- Galat ditampilkan di panel dengan petunjuk, mis. "Autentikasi ditolak. Periksa username dan password", "Kamera menolak koneksi. Periksa IP dan port RTSP", atau "Path stream tidak ditemukan".
- URL RTSP dan kata sandi hanya dipakai server: tidak dikirim ke browser dan disamarkan dari pesan galat. Browser hanya menerima `/hls/<id>/index.m3u8`.
- Dengan `copy`, ffmpeg hanya mengemas ulang tanpa encode, sehingga cocok untuk CPU yang terbatas. Kamera H.265 perlu `libx264`, yang jauh lebih berat di CPU.
- Satu instance server per folder HLS. Jika server sebelumnya mati mendadak dan meninggalkan ffmpeg yatim, ffmpeg itu dihentikan otomatis saat server berikutnya mulai.

Keamanan: `/hls/` dan `/api/live/` belum memakai login. Selama dipakai di jaringan lokal tidak masalah, tetapi tambahkan autentikasi sebelum dashboard dibuka ke luar (tunnel/internet), karena siapa pun yang bisa membuka alamatnya bisa melihat video kamera.

### Memakai ffmpeg/gateway sendiri (mode `hls`)

Jika Anda lebih suka mengelola konversi sendiri (atau memakai MediaMTX/go2rtc), jalankan ffmpeg secara manual (satu baris), kamera H.264:

```
ffmpeg -rtsp_transport tcp -i "rtsp://USER:PASS@192.168.1.10:554/stream1" -c:v copy -an -f hls -hls_time 1 -hls_list_size 6 -hls_flags delete_segments+program_date_time hls/cam1/index.m3u8
```

Buat folder `hls/cam1` dulu. Untuk kamera H.265 ganti `-c:v copy` dengan `-c:v libx264 -preset veryfast -tune zerolatency -g 25 -sc_threshold 0`. Lalu isi `.env`:

```
PS_STREAM_MODE=hls
PS_STREAM_URL=/hls/cam1/index.m3u8
```

Banyak kamera dengan mode campuran (satu baris JSON, diberi kutip tunggal):

```
PS_CAMERAS='[{"id":"cam1","name":"Pintu Utama","mode":"rtsp","rtsp_url":"rtsp://USER:PASSWORD@192.168.1.10:554/stream1"},{"id":"cam2","name":"Area Kasir","mode":"mjpeg","url":"http://192.168.1.50:8081/video"},{"id":"cam3","name":"Gudang","mode":"hls","url":"/hls/cam3/index.m3u8"}]'
```

`id` kamera hanya boleh huruf, angka, `_` dan `-` (dipakai sebagai nama folder HLS).

### Sinkronisasi overlay dengan video

HLS tertunda beberapa detik, sedangkan hasil deteksi tiba lebih cepat. Front-end menyimpan frame deteksi dan menggambar overlay untuk waktu `sekarang - tunda`, dengan interpolasi di antara frame. Pada mode `hls`/`mjpeg` ada slider **Tunda overlay**; geser sampai kotak menempel pada orang di video (tombol **Auto** mengisi dari latensi hls.js). Nilainya diingat per kamera. Kejadian masuk/keluar di feed juga ditahan sampai waktunya, jadi tampil bersamaan dengan video.
Cara paling presisi: beri `ts` deteksi = waktu tangkap frame (jam server tersinkron NTP) dan cocokkan dengan `EXT-X-PROGRAM-DATE-TIME` HLS (sudah diaktifkan oleh `program_date_time` di perintah di atas).

### Status kamera nyata

Selama backend deteksi belum terhubung, kamera `rtsp`/`hls`/`mjpeg` hanya menampilkan video dan pesan "Backend deteksi belum terhubung". Kotak palsu sengaja **tidak** digambar di atas video asli. Sambungkan di `services/detections.py::get_frame()`; zona dan garis hitung kamera itu dikembalikan oleh `get_config()` (hasil kalibrasi).

### Kontrak data live

`GET /api/live/config/?camera=<id>` (sekali saat memuat):

```json
{
  "cameras": [{"id": "cam1", "name": "Pintu Utama", "mode": "rtsp"}],
  "camera":  {"id": "cam1", "name": "Pintu Utama", "mode": "rtsp", "playback": "hls", "url": "/hls/cam1/index.m3u8"},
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
  "stream": {"state": "running", "error": null},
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

- `camera.playback` adalah cara browser memutar video (`hls`, `mjpeg`, `demo`); untuk mode `rtsp` selalu `hls`. `stream` hanya ada untuk kamera `rtsp`: `state` bernilai `starting`, `running`, `error` (dengan teks di `error`), atau `stopped`.
- Semua koordinat dinormalisasi 0–1 terhadap frame; `bbox` = `[x, y, lebar, tinggi]` dari sudut kiri-atas. `floor` hanya dipakai adegan demo; untuk kamera nyata boleh `null`.
- `id` = ID track yang stabil (ByteTrack/DeepSORT). `gender`: `pria`/`wanita`, atau `null` bila tidak diketahui (juga `age`). `type` kejadian: `in`, `out`, atau `zone` (dengan `zone_name`).
- `ts` dan `t` dalam epoch detik pada jam yang sama. `events` berisi kejadian dengan `since < t <= ts`; `key` harus unik agar tidak terhitung dua kali.
- Polling 4 kali per detik cukup untuk satu atau dua kamera. Untuk skala lebih besar, ganti ke WebSocket/SSE; cukup ubah `poll()` di `js/live/controller.js`.

## Model deteksi (YOLO + tracking)

Deteksi berjalan di **proses terpisah** (`run_detector`) supaya inferensi tidak menghambat Django. Worker membaca video
langsung dari kamera lewat OpenCV, mendeteksi orang (YOLO, kelas *person*), melacaknya (ByteTrack), lalu menghitung garis
masuk/keluar, zona, dan dwell. Django hanya mengambil hasilnya lewat HTTP lokal (`127.0.0.1:8765`) dan meneruskannya ke
overlay yang sudah ada. Metode video lain (demo/hls/mjpeg/rtsp) tidak berubah.

**Langkah:**

1. `pip install -r requirements-detector.txt` (memasang `ultralytics`, yang menarik PyTorch; unduhan besar).
2. Di `.env`: `PS_DETECT=true`. Disarankan `PS_DETECT_URL` diisi **sub-stream** beresolusi rendah (Hikvision: channel 102 atau 1502),
   bukan stream utama 720p/1080p. Kosong = memakai `PS_RTSP_URL`.
3. Uji: `python manage.py run_detector --check` (memuat model, membuka stream, mencetak ms/frame).
4. Jalankan dua proses: `python manage.py run_detector` dan `python manage.py runserver`.
5. Di dashboard klik **Kalibrasi garis**: klik dua ujung garis (mis. di pintu), lalu satu titik di sisi *dalam*. Salin JSON ke
   `calibration/<id-kamera>.json`. Worker memuat ulang otomatis (~2 detik); tanpa menjalankan ulang.

Contoh `calibration/cam1.json` (zona ditulis manual, koordinat 0-1 dari kiri-atas):

```json
{
  "line": {"p1": [0.10, 0.55], "p2": [0.90, 0.55], "inside": [0.50, 0.90], "label": "Pintu"},
  "zones": [{"id": "kasir", "name": "Kasir", "polygon": [[0.1,0.1],[0.4,0.1],[0.4,0.4],[0.1,0.4]]}]
}
```

Pengaturan (`.env`): `PS_DETECTOR_MODEL` (default `yolo11n.pt`, diunduh otomatis; `.onnx`/folder OpenVINO juga bisa),
`PS_DETECTOR_DEVICE` (kosong/`cpu`/`0`), `PS_DETECTOR_CONF`, `PS_DETECTOR_IMGSZ`, `PS_DETECTOR_FPS`, `PS_DETECTOR_HOST/PORT`,
`PS_CALIBRATION_DIR`. Per kamera di `PS_CAMERAS`: `"detect": true`, `"detect_url": "..."`.

**Cara hitung masuk/keluar:** titik kaki (tengah-bawah kotak) dibandingkan dengan sisi garis; satu orang dihitung bila melewati
garis **dan** melampaui zona mati ±1,5% frame (meredam kotak yang bergoyang). Pada CPU i5-6200U, mulailah dengan `yolo11n`,
`PS_DETECTOR_IMGSZ=480`-`640`, `PS_DETECTOR_FPS=3`-`5`, lalu lihat angka *ms* di pojok kanan atas video dan sesuaikan; angka itu
nyata, bukan perkiraan. GT 1030 (2 GB) bisa dipakai lewat PyTorch CUDA (`PS_DETECTOR_DEVICE=0`) tetapi manfaatnya kecil dibanding
ongkos pemasangannya; ekspor OpenVINO untuk CPU Intel sering lebih praktis.

**Batas yang perlu diketahui:**

- Orang yang *pertama kali* terdeteksi sudah di seberang garis tidak dihitung; ID bisa tertukar saat orang saling menutupi, sehingga hitungan bisa meleset. Validasi dengan hitung manual beberapa menit sebelum dipercaya.
- Gender dan usia **belum** diisi model (tampil "Orang"/"Tidak diketahui"). Itu butuh model terpisah dan lebih sensitif secara akurasi dan privasi (UU PDP). Kartu KPI, antrean, dwell, dan heatmap di bagian atas dashboard masih data contoh.
- Lisensi: Ultralytics YOLO berlisensi AGPL-3.0 (atau lisensi komersial). Perhatikan bila produk dijual/di-host untuk pihak lain.
- Endpoint worker hanya mendengarkan `127.0.0.1`. `/api/live/` dan `/hls/` masih **tanpa login**; tambahkan autentikasi sebelum dibuka di luar LAN.
- Belum diuji di sini dengan YOLO dan kamera sungguhan (hanya model/capture tiruan, berkas video, dan browser). Jalankan `--check` di mesin Anda.

Tes: `python -m unittest tests.test_detector -v`.

## Menyambung ke backend nyata

1. Ganti isi fungsi di `views.py` agar membaca database/hasil pipeline (YOLO + tracker) alih-alih `mock_data`.
2. Pertahankan bentuk JSON yang sama (lihat `services/mock_data.py`), maka front-end tidak perlu diubah.
3. Denah zona ada di `ZONES` (koordinat 0–1). Sesuaikan dengan layout lantai dan posisi kamera sebenarnya.
4. Heatmap: kirim grid `rows × cols` (`values` 0–1, urut baris demi baris), umumnya dari akumulasi titik kaki orang yang dipetakan ke denah lewat homography.

## Catatan privasi

Estimasi gender/usia bersifat perkiraan agregat dan bisa keliru. Simpan hanya angka agregat (bukan wajah atau identitas), beri pemberitahuan di lokasi, dan pastikan sesuai UU PDP serta kebijakan internal.
