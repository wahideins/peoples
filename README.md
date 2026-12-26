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
| Video langsung + hasil deteksi | Panel paling atas: kotak, ID, jejak, zona, garis hitung, tabel dan feed kejadian | `/api/live/config/`, `/api/live/`, `/cameras/<id>/stream.mjpg`, `/hls/` |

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
| `PS_CAMERA_NAME`, `PS_STREAM_MODE`, `PS_STREAM_URL`, `PS_RTSP_URL` | satu kamera; mode `demo`/`rtsp`/`m3u8`/`hls`/`mjpeg` (`PS_RTSP_URL` untuk rtsp, `PS_STREAM_URL` untuk m3u8/hls/mjpeg) | demo |
| `PS_CAMERAS` | banyak kamera (campur mode bebas), satu baris JSON; menggantikan empat variabel di atas | – |
| `PS_RTSP_TRANSPORT` | `tcp` atau `udp` (mode rtsp) | `tcp` |
| `PS_STREAM_MAX_WIDTH`, `PS_STREAM_JPEG_QUALITY`, `PS_STREAM_MAX_FPS` | ukuran/kualitas/laju MJPEG ke browser (mode rtsp) | `1280`, `80`, `15` |
| `PS_STREAM_IDLE_SECONDS` | pembaca RTSP berhenti bila tak ada penonton sekian detik (kamera berdeteksi tidak pernah berhenti) | `20` |
| `PS_HLS_ROOT` | folder berkas HLS yang disajikan di `/hls/` (mode `hls` dari gateway eksternal) | `hls` |

Variabel yang sudah diset di lingkungan proses (mis. `$env:DJANGO_DEBUG="false"`) menimpa isi `.env`. Nilai salah (boolean tidak valid, JSON rusak, `DJANGO_SECRET_KEY` kosong) langsung menghasilkan pesan galat yang jelas saat server dimulai. Struktur aplikasi (`INSTALLED_APPS`, `MIDDLEWARE`, `TEMPLATES`, dst.) tetap di kode. Di Windows, sunting `.env` dengan editor teks, jangan dengan `echo >` di PowerShell (menghasilkan UTF-16).

Buka http://127.0.0.1:8000/. Grafik digambar server (HTML/CSS/SVG), tanpa pustaka grafik. Font Inter dan Space Grotesk dimuat dari Google Fonts (tanpa internet dipakai font sistem); hls.js hanya dimuat dari CDN untuk kamera mode `hls`. Panel video langsung langsung berjalan dalam mode demo tanpa kamera.

## Struktur

```
peoplesense/
├── manage.py
├── .env.example                 # salin menjadi .env (tidak di-commit)
├── config/                      # settings (dibaca dari .env), env.py (pemuat), urls, wsgi
├── templates/
│   ├── base.html  includes/     # kerangka, daftar stylesheet, ikon
│   └── dashboard/               # stream/analysis/settings.html, partials/ (header, camera_tabs, kpi_cards, panel analitik, dialog)
├── static/
│   ├── css/                     # tokens, base, layout, components/ (gaya sama dengan TrafficSense)
│   └── js/                      # main, state, config, api (modul ES), modules/ (panels, controls, clock, stream-bridge),
│                                #   live/ (pemutar video), pages/ (editor zona, kamera, model)
└── apps/dashboard/
    ├── apps.py  runtime.py  urls.py   # runtime: menyambungkan stream + deteksi; autostart saat server hidup
    ├── views/
    │   ├── pages.py             # halaman Stream, Analisis, Pengaturan
    │   ├── panels.py            # potongan HTML panel: /panels/<nama>/?camera=&range=
    │   ├── api.py               # endpoint JSON analitik (/api/*)
    │   ├── live.py              # konfigurasi kamera, deteksi live, video MJPEG, penyaji berkas HLS, kalibrasi
    │   ├── cameras.py           # API kamera (tambah, uji, ubah, hapus, sambung ulang)
    │   └── model.py             # API pengaturan model
    ├── services/
    │   ├── cameras.py           # daftar kamera (env + data/cameras.json), validasi, URL
    │   ├── model_settings.py    # pengaturan model (.env + data/model.json)
    │   ├── panels.py            # konteks panel Analisis (batang, heatmap, tabel) siap render
    │   ├── mock_data.py  live_sim.py  detections.py  dwell.py
    ├── streaming/               # pembaca RTSP/m3u8 (OpenCV) -> MJPEG: reader, manager, mjpeg, frames, capture
    ├── detection/               # pipeline, manager, model (YOLO), onnx_model, analytics, calibration, state
    ├── management/commands/check_detector.py
    └── tests/                   # python -m unittest discover -s apps/dashboard/tests -t .
hls/                             # berkas HLS dari gateway eksternal, disajikan di /hls/
calibration/                     # <id-kamera>.json: garis hitung & zona
data/                            # cameras.json: kamera yang ditambah lewat UI (rahasia; tidak di-commit)
```

## Video langsung & hasil deteksi

Panel ini mendukung empat mode sumber video, diatur per kamera di `.env`. Semuanya bisa dicampur dalam satu dashboard lewat `PS_CAMERAS`; pemilih kamera muncul otomatis bila ada lebih dari satu.

| Mode | Isi | Keterangan |
|---|---|---|
| `rtsp` | `rtsp://…` dari kamera | server membaca RTSP dengan OpenCV dan mengirimkannya ke browser sebagai MJPEG; kotak deteksi digambar di frame; lihat bagian di bawah |
| `hls` | alamat `.m3u8` yang sudah ada | mis. dari MediaMTX/go2rtc atau ffmpeg yang Anda jalankan sendiri; pemutar hls.js dimuat dari CDN hanya di mode HLS (Safari memutar HLS secara native) |
| `mjpeg` | alamat stream MJPEG | latensi rendah, tetapi boros bandwidth |
| `demo` | adegan simulasi di kanvas + deteksi simulasi | langsung jalan tanpa kamera; lengkap dengan kotak, ID, jejak, hitungan masuk/keluar |

### Kamera RTSP

Browser **tidak bisa memutar RTSP**, jadi untuk mode `rtsp` Django sendiri membaca stream dengan OpenCV (thread per kamera), menyandikan tiap frame menjadi JPEG, dan mengirimkannya sebagai MJPEG ke `<img>` (`/cameras/<id>/stream.mjpg`). Tanpa ffmpeg terpisah. Cukup isi `.env`:

```
PS_STREAM_MODE=rtsp
PS_RTSP_URL=rtsp://USER:PASSWORD@192.168.1.10:554/stream1
```

Karakter khusus di kata sandi harus di-URL-encode (`@` → `%40`, `#` → `%23`). Path stream RTSP berbeda tiap merek (mis. `/stream1`, `/Streaming/Channels/101`, `/cam/realmonitor?channel=1&subtype=0`); cek di manual kamera, atau uji dulu di VLC. Pasang dependensi dengan `pip install -r requirements.txt` (OpenCV ikut terpasang).

Cara kerjanya (sama dengan TrafficSense):
- Pembaca dimulai saat ada yang menonton dan dihentikan `PS_STREAM_IDLE_SECONDS` setelah penonton terakhir pergi. Kamera yang berdeteksi dinyalakan sejak `runserver` mulai dan tidak pernah berhenti, supaya penghitungan tidak bergantung pada ada-tidaknya penonton.
- Bila stream putus, pembaca menyambung ulang otomatis dengan jeda bertambah (2 detik sampai 30 detik). Selama itu browser menerima gambar "Menghubungkan ke kamera…".
- Audio kamera diabaikan (tidak dipakai, dan sering memicu peringatan "Error parsing AU header").
- URL RTSP dan kata sandi hanya dipakai server: tidak dikirim ke browser dan tidak ada di pesan status. Browser hanya menerima `/cameras/<id>/stream.mjpg`.
- Frame lebih lebar dari `PS_STREAM_MAX_WIDTH` diperkecil, dan pengiriman dibatasi `PS_STREAM_MAX_FPS`; pembacaan dari kamera tetap penuh. Bila bandwidth ke browser terbatas, turunkan keduanya.
- Satu penonton memakai satu thread server. Dengan beberapa worker (gunicorn dst.), tiap worker membuka pembacanya sendiri.

Keamanan: `/cameras/…`, `/hls/` dan `/api/live/` belum memakai login. Selama dipakai di jaringan lokal tidak masalah, tetapi tambahkan autentikasi sebelum dashboard dibuka ke luar (tunnel/internet), karena siapa pun yang bisa membuka alamatnya bisa melihat video kamera.

`id` kamera hanya boleh huruf, angka, `_` dan `-`.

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

`id` kamera hanya boleh huruf, angka, `_` dan `-` .

### Sinkronisasi overlay dengan video

- **Kamera `rtsp` berdeteksi:** kotak, zona, dan garis digambar server langsung di frame sebelum dikirim, jadi selalu menempel pada orang di gambar dan tidak ada yang perlu disetel (slider tunda dan kotak lapisan disembunyikan). Browser hanya menampilkan tabel, hitungan, dan feed kejadian.
- **Mode `hls`/`mjpeg`/`demo`:** HLS tertunda beberapa detik, sedangkan hasil deteksi tiba lebih cepat. Front-end menyimpan frame deteksi dan menggambar overlay untuk waktu `sekarang - tunda`, dengan interpolasi di antara frame. Pada mode `hls`/`mjpeg` ada slider **Tunda overlay**; geser sampai kotak menempel pada orang di video (tombol **Auto** mengisi dari latensi hls.js). Nilainya diingat per kamera. Kejadian masuk/keluar di feed juga ditahan sampai waktunya.

### Status kamera nyata

Kamera `rtsp` tanpa `PS_DETECT=true`, serta kamera `hls`/`mjpeg`, hanya menampilkan video dan pesan "Deteksi nonaktif untuk kamera ini". Kotak palsu sengaja **tidak** digambar di atas video asli.

### Kontrak data live

`GET /api/live/config/?camera=<id>` (sekali saat memuat):

```json
{
  "cameras": [{"id": "cam1", "name": "Pintu Utama", "mode": "rtsp"}],
  "camera":  {"id": "cam1", "name": "Pintu Utama", "mode": "rtsp", "playback": "mjpeg", "url": "/cameras/cam1/stream.mjpg", "annotated": true},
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
  "events": [{"key": "360000055:in", "t": 1797563360.2, "type": "in", "id": 55, "gender": "pria", "age": "25–34"}],
  "zone_stats": [{"id": "kasir", "name": "Kasir", "min_dwell_s": 3, "inside": 1, "longest_now_s": 4.2, "visits": 12, "avg_s": 18.4, "median_s": 15.0, "p90_s": 41.0, "max_s": 63.0, "total_s": 220.8, "recent": [{"id": 7, "dwell_s": 22.1, "t": 1797563360.2}]}],
}
```

- `camera.playback` adalah cara browser memutar video (`hls`, `mjpeg`, `demo`); untuk mode `rtsp` selalu `mjpeg` (`annotated: true` bila kotak digambar server). `stream` hanya ada untuk kamera `rtsp`: `state` bernilai `starting`, `running`, `error` (dengan teks di `error`), atau `stopped`.
- Semua koordinat dinormalisasi 0–1 terhadap frame; `bbox` = `[x, y, lebar, tinggi]` dari sudut kiri-atas. `floor` hanya dipakai adegan demo; untuk kamera nyata boleh `null`.
- `id` = ID track yang stabil (ByteTrack/DeepSORT). `gender`: `pria`/`wanita`, atau `null` bila tidak diketahui (juga `age`). `type` kejadian: `in`, `out`, atau `zone` (dengan `zone_name`).
- `ts` dan `t` dalam epoch detik pada jam yang sama. `events` berisi kejadian dengan `since < t <= ts`; `key` harus unik agar tidak terhitung dua kali.
- Polling 4 kali per detik cukup untuk satu atau dua kamera. Untuk skala lebih besar, ganti ke WebSocket/SSE; cukup ubah `poll()` di `js/live/controller.js`.

## Halaman & Pengaturan zona

| Halaman | URL | Isi |
|---|---|---|
| Stream | `/stream/` (juga `/`) | video langsung, kotak deteksi, hitungan masuk/keluar, tabel dwell per zona, kejadian terbaru |
| Analisis | `/analisis/` | KPI, lalu lintas, demografi, antrian, dwell time per zona, heatmap |
| Pengaturan | `/pengaturan/` | editor zona dan garis hitung di atas gambar kamera, plus dwell time langsung |

**Editor zona.** Pilih kamera RTSP, lalu: alat *Zona* (klik titik sudut, tutup dengan klik titik pertama / Enter / klik ganda; Backspace
mengurungkan, Esc membatalkan), alat *Garis hitung* (dua ujung + satu titik di sisi dalam), alat *Pilih* (seret titik sudut, geser zona,
Delete menghapus). Tiap zona punya nama dan **batas minimum kunjungan** (`min_dwell_s`, default 3 detik). Tekan **Simpan**; perubahan yang
belum disimpan ditandai dan ditanyakan saat meninggalkan halaman.

**Definisi dwell time.** Satu *kunjungan* = satu track yang terus berada di satu zona (diukur dari titik kaki, tengah-bawah kotak). Kunjungan
dicatat saat orang keluar zona atau track hilang, dan hanya bila durasinya >= `min_dwell_s`. Statistik: jumlah kunjungan, rata-rata, median, P90,
terlama, sedang di dalam, terlama saat ini. Zona yang tumpang tindih: zona pertama dalam daftar yang dipakai. Kejadian `zone_out`
(dengan `dwell_s`) muncul di daftar kejadian. Kartu dwell di Analisis memakai data nyata bila kamera berdeteksi punya zona, selain itu data contoh.

**Batasan.** Statistik dwell tersimpan tiap 30 detik dan dipulihkan setelah restart pada hari yang sama (lihat "Data analitik tersimpan"); kunjungan yang sedang berlangsung saat restart tidak terhitung. Bila pelacak berganti ID (orang tertutup), satu kunjungan
terpecah jadi dua. Endpoint tulis: `POST /api/calibration/<id>/` (JSON `{line, zones}`, dilindungi CSRF, maks. 64 KB, divalidasi, ditulis atomik).
Nonaktifkan penyuntingan dengan `PS_SETTINGS_EDITABLE=false`. **Belum ada login**: `/pengaturan/`, `/api/calibration/`, `/api/live/` dan `/cameras/...`
terbuka bagi siapa pun yang bisa menjangkau server. Jangan dibuka ke internet tanpa autentikasi (mis. di balik reverse proxy dengan login).

### Mode `m3u8`: server mengambil playlist HLS

Mode `hls` hanya memutar playlist di browser (tanpa deteksi). Mode **`m3u8`** membuat *server* yang membuka playlist `http(s)://…/index.m3u8` dengan OpenCV/FFmpeg,
lalu memperlakukannya persis seperti kamera RTSP: disajikan ke browser sebagai MJPEG, bisa `detect`, zona, garis hitung, dan dwell time.

```env
PS_STREAM_MODE=m3u8
PS_STREAM_URL=https://contoh.com/live/index.m3u8?token=RAHASIA
PS_DETECT=true
```

Atau lewat kartu **Kamera** di Pengaturan (mode m3u8; login bisa diisi di kolom terpisah). URL, kata sandi, dan token di query hanya ada di server; daftar kamera
untuk browser berisi alamat tanpa query. Catatan: playlist VOD (bukan live) berakhir lalu diputar ulang dari awal; latensi HLS lazimnya beberapa detik;
`PS_RTSP_TRANSPORT` tidak berlaku. Seperti RTSP, server yang membuka alamat tersebut, jadi batasi siapa yang boleh memakai halaman Pengaturan.

### Pengaturan model deteksi (gaya TrafficSense)

Kartu **Model deteksi** di Pengaturan mengubah model tanpa menyunting `.env`: pilih model, skor minimum (`conf`), NMS IoU, ukuran masukan (`imgsz`, kelipatan 32), frame deteksi per detik, dan
device (untuk `.pt`). Tombol **Terapkan** menyimpan ke `data/model.json` dan memulai ulang deteksi dengan model baru; hitungan hari ini tidak hilang (disimpan dulu, dipulihkan setelahnya).
**Kembalikan bawaan .env** menghapus penimpaan itu. Tabel di bawahnya menampilkan status tiap kamera (memuat / berjalan / model tidak tersedia + alasannya, ms/frame, FPS).

- **Model `.onnx`** (seperti TrafficSense): dijalankan `onnxruntime` di CPU, tanpa PyTorch. Hanya kelas *person* yang dipakai, dilacak dengan pelacak IoU. Ekspor sekali di komputer berinternet:
  `pip install ultralytics` lalu `yolo export model=yolo11n.pt format=onnx imgsz=640`, taruh hasilnya di `models/`, `pip install onnxruntime`, lalu pilih di UI. Cocok untuk i5 tanpa GPU.
- **Model `.pt`**: Ultralytics + ByteTrack (butuh `pip install -r requirements-detector.txt`). Nama preset (`yolo11n.pt`, dll.) diunduh otomatis saat pertama dipakai.
- Pilihan hanya dari folder `models/` (`PS_MODELS_DIR`), model bawaan `.env`, dan preset: browser tidak bisa menyuruh server memuat jalur sembarang.
- Bila pustaka belum terpasang atau berkas rusak, kartu menampilkan pesannya; kamera tetap menayangkan video tanpa deteksi.
- Variabel `.env`: `PS_DETECTOR_MODEL/CONF/IMGSZ/FPS/DEVICE/NMS_IOU` (bawaan), `PS_MODELS_DIR`, `PS_MODEL_SETTINGS_FILE`. Endpoint: `GET/POST/DELETE /api/model/` (CSRF, maks. 4 KB, dikunci `PS_SETTINGS_EDITABLE=false`).
- Menerapkan model menghentikan deteksi beberapa detik (memuat model + sambung ulang stream). Seperti pengaturan lain, belum ada login.

### Dialog di halaman Stream (gaya TrafficSense)

Selain halaman Pengaturan, halaman **Stream** punya tombol langsung di atas video: **+ Tambah kamera** (dialog dengan uji koneksi), **Kalibrasi** (dialog editor zona & garis di atas
gambar kamera yang sedang dipilih), **Sambung ulang** (membuka ulang stream tanpa mereset hitungan), dan **Hapus** (khusus kamera yang ditambah lewat UI). Dialog dan halaman
Pengaturan memakai kode yang sama, jadi hasilnya identik. Setelah kamera ditambah, halaman dimuat ulang dengan kamera itu terpilih.

**Alamat yang ditolak.** Untuk kamera rtsp/m3u8 server menolak host link-local (termasuk endpoint metadata cloud `169.254.169.254` dan bentuk IPv4 tak lazim seperti `2852039166`),
multicast, `0.0.0.0`, alamat cadangan, dan `metadata.google.internal`. Alamat LAN (10.x, 192.168.x) dan `localhost` tetap boleh karena CCTV memang di sana.
Ini hanya pengaman dasar, bukan pengganti autentikasi.

**Data analitik tersimpan.** Hitungan masuk/keluar dan statistik dwell disimpan ke `data/analytics/<id-kamera>.json` tiap 30 detik (dan saat deteksi dihentikan), lalu dipulihkan saat server
hidup ulang **untuk hari yang sama**. Pergantian hari mereset hitungan secara otomatis. Folder diatur lewat `PS_STATE_DIR`. Yang tidak disimpan: orang yang sedang berada di zona saat restart
(kunjungannya tidak terhitung), daftar kejadian, dan jejak track. Menghapus kamera menghapus berkas datanya.

### Menambah kamera dari halaman Pengaturan

Kartu **Kamera** di `/pengaturan/` menambah, mengubah, dan menghapus kamera tanpa menyunting `.env`: pilih mode (`rtsp`, `m3u8`, `mjpeg`, `hls`, `demo`),
isi alamat, dan untuk RTSP isi username dan kata sandi di kolom terpisah (karakter seperti `@` otomatis di-encode). **Uji koneksi** membuka stream RTSP
dari server dan membaca satu frame (maks. ~15 detik, satu uji pada satu waktu). Kamera RTSP dengan *Aktifkan deteksi* langsung dinyalakan; kamera baru
langsung muncul di halaman Stream dan di editor zona.

- Kamera disimpan di `data/cameras.json` (`PS_CAMERAS_FILE`), izin 0600, ditulis atomik. Berkas ini **berisi URL beserta kata sandi kamera**: jangan dibagikan
  atau di-commit (`data/` ada di `.gitignore`). Kata sandi tidak dienkripsi; lindungi dengan izin berkas dan akses ke server.
- Browser tidak pernah menerima URL RTSP atau kata sandi: daftar kamera hanya berisi alamat tanpa login. Saat mengubah, kosongkan alamat/login untuk mempertahankan yang tersimpan.
- Kamera dari `.env` tetap berlaku, tampil berlabel "dari .env", dan hanya bisa diubah di `.env`. ID kamera UI dibuat otomatis dari nama.
- Mode `hls`/`mjpeg` dibuka langsung oleh browser, jadi alamatnya tidak boleh memuat user:password dan tidak diuji dari server.
- Menghapus kamera menghentikan pembaca dan deteksinya; berkas `calibration/<id>.json` tetap ada.
- Endpoint: `GET/POST /api/cameras/`, `POST/DELETE /api/cameras/<id>/`, `POST /api/cameras/test/`. Dilindungi CSRF, maks. 8 KB, dan dikunci oleh `PS_SETTINGS_EDITABLE=false`.
  Sama seperti halaman Pengaturan lain, **belum ada login**: siapa pun di jaringan yang bisa membuka dashboard bisa menambah kamera dan memicu uji koneksi ke alamat RTSP
  pilihannya dari server. Jangan dibuka ke internet tanpa autentikasi.

## Model deteksi (YOLO + tracking)

Deteksi berjalan **di dalam proses Django**, seperti TrafficSense: pembaca RTSP menawarkan tiap frame ke pipeline deteksi
(thread terpisah) lewat `on_frame`. Pipeline hanya menerima frame bila sudah waktunya (`PS_DETECTOR_FPS`) dan modelnya tidak
sedang sibuk; frame lain dibuang, sehingga model yang lambat tidak menumpuk antrean dan tidak memperlambat video. Hasilnya
(YOLO, kelas *person*, + ByteTrack, lalu hitung garis masuk/keluar, zona, dwell) digambar langsung di frame video dan dikirim
juga lewat `/api/live/` untuk tabel dan feed kejadian. Mode video lain (demo/hls/mjpeg) tidak berubah.

**Langkah:**

1. `pip install -r requirements-detector.txt` (memasang `ultralytics`, yang menarik PyTorch; unduhan besar).
2. Di `.env`: `PS_STREAM_MODE=rtsp`, `PS_RTSP_URL=...`, dan `PS_DETECT=true`. Video yang dilihat dan yang dianalisis adalah stream yang sama;
   bila CPU lemah, pakai sub-stream (Hikvision: channel 102/1502) di `PS_RTSP_URL`.
3. Uji tanpa server: `python manage.py check_detector` (memuat model, membuka stream, mengukur ms/frame).
4. Jalankan `python manage.py runserver` (cukup satu proses). Kamera berdeteksi menyala sejak server mulai; model dimuat di latar
   belakang, jadi dashboard menampilkan "Memuat model deteksi…" beberapa detik. Pakai `--noreload` bila tidak sedang mengubah kode
   (autoreload memuat ulang model dan mengulang ID pelacak dari nol).
5. Buka halaman **Pengaturan** untuk menggambar garis hitung dan zona (lihat bagian berikut). Berkas `calibration/<id-kamera>.json` dibuat
   otomatis dan dimuat ulang oleh pipeline dalam beberapa detik, tanpa menjalankan ulang server.

Contoh `calibration/cam1.json` (bisa juga ditulis manual, koordinat 0-1 dari kiri-atas):

```json
{
  "line": {"p1": [0.10, 0.55], "p2": [0.90, 0.55], "inside": [0.50, 0.90], "label": "Pintu"},
  "zones": [{"id": "kasir", "name": "Kasir", "polygon": [[0.1,0.1],[0.4,0.1],[0.4,0.4],[0.1,0.4]]}]
}
```

Pengaturan (`.env`): `PS_DETECT`, `PS_DETECTOR_MODEL` (default `yolo11n.pt`, diunduh otomatis; `.onnx`/folder OpenVINO juga bisa),
`PS_DETECTOR_DEVICE` (kosong = otomatis; `cpu`; `0` hanya bila PyTorch versi CUDA terpasang), `PS_DETECTOR_CONF`,
`PS_DETECTOR_IMGSZ`, `PS_DETECTOR_FPS`, `PS_DETECTOR_TRACKER`, `PS_CALIBRATION_DIR`. Per kamera di `PS_CAMERAS`: `"detect": true`
(hanya mode `rtsp`).

**Cara hitung masuk/keluar:** titik kaki (tengah-bawah kotak) dibandingkan dengan sisi garis; satu orang dihitung bila melewati
garis **dan** melampaui zona mati ±1,5% frame (meredam kotak yang bergoyang). Pada CPU i5-6200U, mulailah dengan `yolo11n`,
`PS_DETECTOR_IMGSZ=480`-`640`, `PS_DETECTOR_FPS=3`-`5`, lalu lihat angka *ms* di pojok kanan atas video dan sesuaikan; angka itu
nyata, bukan perkiraan. GT 1030 (2 GB) bisa dipakai lewat PyTorch CUDA (`PS_DETECTOR_DEVICE=0`) tetapi manfaatnya kecil dibanding
ongkos pemasangannya; ekspor OpenVINO untuk CPU Intel sering lebih praktis.

**Batas yang perlu diketahui:**

- Orang yang *pertama kali* terdeteksi sudah di seberang garis tidak dihitung; ID bisa tertukar saat orang saling menutupi, sehingga hitungan bisa meleset. Validasi dengan hitung manual beberapa menit sebelum dipercaya.
- Gender dan usia **belum** diisi model (tampil "Orang"/"Tidak diketahui"). Itu butuh model terpisah dan lebih sensitif secara akurasi dan privasi (UU PDP). Kartu KPI, antrean, dwell, dan heatmap di bagian atas dashboard masih data contoh.
- Lisensi: Ultralytics YOLO berlisensi AGPL-3.0 (atau lisensi komersial). Perhatikan bila produk dijual/di-host untuk pihak lain.
- `/cameras/…`, `/api/live/` dan `/hls/` masih **tanpa login**; tambahkan autentikasi sebelum dibuka di luar LAN.
- Deteksi ikut menumpang proses web, jadi cocok untuk satu mesin/pengembangan. Di produksi dengan banyak worker, tiap worker memuat model dan membuka kamera sendiri; pisahkan ke layanan tersendiri bila itu masalah.
- Belum diuji di sini dengan YOLO dan kamera sungguhan (hanya model/capture tiruan, berkas video, dan browser). Jalankan `check_detector` di mesin Anda.

Tes: `python -m unittest discover -s apps/dashboard/tests -t . -v`.

## Menyambung ke backend nyata

1. Ganti isi fungsi di `apps/dashboard/views/api.py` agar membaca database/hasil pipeline (YOLO + tracker) alih-alih `mock_data`.
2. Pertahankan bentuk JSON yang sama (lihat `services/mock_data.py`), maka front-end tidak perlu diubah.
3. Denah zona ada di `ZONES` (koordinat 0–1). Sesuaikan dengan layout lantai dan posisi kamera sebenarnya.
4. Heatmap: kirim grid `rows × cols` (`values` 0–1, urut baris demi baris), umumnya dari akumulasi titik kaki orang yang dipetakan ke denah lewat homography.

## Catatan privasi

Estimasi gender/usia bersifat perkiraan agregat dan bisa keliru. Simpan hanya angka agregat (bukan wajah atau identitas), beri pemberitahuan di lokasi, dan pastikan sesuai UU PDP serta kebijakan internal.


## Tampilan dan panel

Gaya (token warna, kartu, tombol, dialog, header) mengikuti TrafficSense. Halaman Stream dan Analisis memakai **panel yang dirender server**: tiap panel punya atribut `data-panel`, `data-depends` (state yang memicu muat ulang: `camera`, `range`) dan `data-refresh="live"` (ikut polling). `panels.js` mengambil potongan HTML dari `/panels/<nama>/` lalu menggantinya. Pilihan kamera dan periode tersimpan di URL (`?camera=&range=`). Selang polling diatur `PS_PANEL_REFRESH_MS` (default 5000).

## Pengujian

- Unit: `python -m unittest discover -s apps/dashboard/tests -t .` (60 tes: deteksi, dwell, persistensi, kamera, model, panel).
- Yang sudah dicoba di browser (Chromium, server uji dengan RTSP palsu dan HLS ffmpeg): ketiga halaman, tab kamera dan periode, dialog tambah kamera, kalibrasi zona dan dwell, sambung ulang, hapus kamera, kartu model (terapkan, model rusak, validasi, reset), layar ponsel 390 px tanpa gulir horizontal.
- Belum dicoba: kamera Hikvision asli, model YOLO/ONNX asli, dan menjalankan lewat Django asli (sandbox tidak punya Django). Jalankan `python manage.py runserver` dan periksa ketiga halaman sekali.

## Owner / Staff

Orang berperan Owner atau Staff **tidak dihitung sebagai pengunjung**: tidak masuk hitungan masuk/keluar, kunjungan zona, dan dwell. Mereka tetap tampil di video (kotak teal untuk Staff, ungu untuk Owner) dan di tile "Staf/Owner" pada halaman Stream. Dua cara menandai:

1. **Zona khusus staf.** Di Kalibrasi, centang "Zona khusus staf" pada zona (mis. dapur, belakang kasir). Orang yang masuk zona itu otomatis Staff selama masih terlacak, juga setelah keluar dari zona.
2. **Tanda manual.** Di tabel "Terdeteksi sekarang", pilih peran (Otomatis / Pengunjung / Staff / Owner) dan isi ID custom (maks. 24 karakter, mis. `S-01`). "Pengunjung" memaksa orang di zona staf tetap dihitung pengunjung; "Otomatis" menghapus tanda.

**Batas penting:** tanda manual menempel pada nomor jejak (#id) dari tracker, bukan pada orangnya. Saat orang keluar frame lama atau tertutup, jejaknya putus, tandanya hilang, dan perlu ditandai lagi. Untuk pengenalan otomatis tanpa campur tangan lihat bagian pelatihan ulang di bawah. Endpoint: `POST /api/tags/<kamera>/` (CSRF, dikunci bila `PS_SETTINGS_EDITABLE=false`, belum ada login).

### Pengenalan otomatis tanpa tanda manual (belum ada)

Agar peran tidak hilang saat orang keluar frame, model harus mengenali *tampilan* orangnya, bukan nomor jejak. Dua jalur:

- **Latih ulang detektor dengan kelas `staff`** (dan `person`) memakai foto dari kamera Anda (mis. lewat Roboflow). Cocok bila staf berseragam: peran dinilai per frame, jadi tetap benar setelah keluar-masuk frame. Tidak bisa membedakan individu (mis. Owner tertentu) dan perlu ratusan gambar berlabel dari sudut kamera yang sama.
- **Model ReID** (embedding penampilan) dengan pendaftaran orang (enroll) dari beberapa foto. Bisa mengenali individu, tetapi lebih berat di CPU, kurang akurat saat pakaian berubah, dan memproses data pribadi: butuh persetujuan orang yang didaftarkan.

## Pengaturan stream per kamera

Di form kamera (Pengaturan, atau dialog Tambah/Ubah kamera di Stream) untuk mode rtsp/m3u8 ada bagian **Pengaturan stream (opsional)**. Kosong = pakai bawaan dari `.env`/pengaturan model.

| Pengaturan | Isi | Fungsi |
|---|---|---|
| Lebar maksimal | 160-3840 px, 0 = asli | Gambar ke browser diperkecil bila lebih lebar. Deteksi tetap memakai frame penuh. |
| Lebar minimal | 160-3840 px, 0 = mati | Bila sumber lebih sempit muncul peringatan di Stream. Gambar tidak dibesarkan. |
| FPS maksimal | 1-60 | Batas kirim ke browser (membaca dan mendeteksi tetap semua frame). |
| Kualitas JPEG | 30-95 | Ukuran/kualitas gambar ke browser. |
| Transport RTSP | tcp / udp | Hanya RTSP. TCP lebih andal; UDP lebih hemat bila jaringan mendukung. |
| FPS deteksi | 0,5-30 | Kecepatan analisis untuk kamera ini (bawaan: pengaturan model). |

Menyimpan perubahan menyambung ulang stream kamera itu (hitungan deteksi tetap tersimpan). Resolusi sumber sendiri ditentukan kamera: untuk resolusi lebih rendah pakai sub-stream (Hikvision: `/Streaming/Channels/102`). Kamera dari `.env` bisa diberi `"stream": {"max_width": 960, "max_fps": 10}` di `PS_CAMERAS` (nilai tidak valid diabaikan). Bila `OPENCV_FFMPEG_CAPTURE_OPTIONS` diatur di lingkungan, nilainya menggantikan transport per kamera.
