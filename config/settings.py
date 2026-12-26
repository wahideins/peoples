"""Pengaturan Django untuk PeopleSense (tahap front-end).

Semua nilai yang bergantung pada lingkungan dibaca dari berkas .env di folder proyek
(lihat .env.example) atau dari variabel lingkungan proses. Yang tetap di kode hanyalah
struktur aplikasi (INSTALLED_APPS, MIDDLEWARE, TEMPLATES, dst.), karena itu bukan konfigurasi
per-lingkungan.
"""
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

import re

from .env import env_bool, env_float, env_int, env_json, env_list, env_str, load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _path(value):
    """Path relatif dihitung dari folder proyek."""
    p = Path(value)
    return p if p.is_absolute() else BASE_DIR / p


# --- Inti Django --------------------------------------------------------------
SECRET_KEY = env_str("DJANGO_SECRET_KEY", required=True)
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", [])
# Wajib diisi bila diakses lewat domain/tunnel HTTPS, mis. https://dashboard.contoh.com
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "apps.dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Database -----------------------------------------------------------------
# Tahap ini belum memakai database; konfigurasi disiapkan untuk tahap backend.
_db_engine = env_str("DB_ENGINE", "django.db.backends.sqlite3")
_db_name = env_str("DB_NAME", "db.sqlite3")
DATABASES = {
    "default": {
        "ENGINE": _db_engine,
        "NAME": _path(_db_name) if _db_engine.endswith("sqlite3") else _db_name,
    }
}
for _key in ("USER", "PASSWORD", "HOST", "PORT"):
    _value = env_str("DB_" + _key)
    if _value is not None:
        DATABASES["default"][_key] = _value

# --- Internasionalisasi -------------------------------------------------------
LANGUAGE_CODE = env_str("DJANGO_LANGUAGE_CODE", "id")
TIME_ZONE = env_str("DJANGO_TIME_ZONE", "Asia/Jakarta")
USE_I18N = env_bool("DJANGO_USE_I18N", True)
USE_TZ = env_bool("DJANGO_USE_TZ", True)

# --- Video langsung -----------------------------------------------------------
# mode: "demo"  -> adegan simulasi + deteksi simulasi (tanpa kamera)
#       "rtsp"  -> kamera RTSP; server membaca RTSP (OpenCV) dan menyajikannya ke browser sebagai MJPEG
#       "hls"   -> stream HLS (.m3u8) yang sudah ada, mis. dari MediaMTX/go2rtc
#       "mjpeg" -> stream MJPEG (latensi rendah)
# Browser TIDAK bisa memutar RTSP langsung. Pada mode "rtsp", URL RTSP (beserta kata sandinya)
# hanya dipakai server dan tidak pernah dikirim ke browser. Bila deteksi aktif, kotak digambar
# server langsung di frame video.
# Satu kamera: PS_CAMERA_NAME, PS_STREAM_MODE, PS_STREAM_URL (hls/mjpeg) atau PS_RTSP_URL (rtsp).
# Banyak kamera: PS_CAMERAS berisi daftar JSON dan menggantikan variabel-variabel di atas.
CAMERA_MODES = ("demo", "rtsp", "m3u8", "hls", "mjpeg")
SERVER_MODES = ("rtsp", "m3u8")  # dibaca server (OpenCV), disajikan sebagai MJPEG, bisa dideteksi

_cameras = env_json("PS_CAMERAS")
if _cameras is None:
    _cameras = [
        {
            "id": "cam1",
            "name": env_str("PS_CAMERA_NAME", "Kamera Pintu Utama"),
            "mode": env_str("PS_STREAM_MODE", "demo"),
            "url": env_str("PS_STREAM_URL", ""),
            "rtsp_url": env_str("PS_RTSP_URL", ""),
        }
    ]
if not (isinstance(_cameras, list) and _cameras and all(isinstance(c, dict) and "id" in c for c in _cameras)):
    raise ImproperlyConfigured('PS_CAMERAS harus berupa daftar JSON tidak kosong, tiap elemen berisi "id".')

_seen_ids = set()
for _cam in _cameras:
    _cam["id"] = str(_cam["id"])
    _cam.setdefault("mode", "demo")
    # id dipakai sebagai nama folder HLS dan bagian URL, jadi dibatasi ke karakter aman.
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", _cam["id"]):
        raise ImproperlyConfigured(f'id kamera {_cam["id"]!r} tidak valid: gunakan huruf, angka, "_" atau "-" (maks 40).')
    if _cam["id"] in _seen_ids:
        raise ImproperlyConfigured(f'id kamera {_cam["id"]!r} dipakai lebih dari sekali.')
    _seen_ids.add(_cam["id"])
    if _cam["mode"] not in CAMERA_MODES:
        raise ImproperlyConfigured(f'Mode kamera {_cam["id"]!r} tidak dikenal: {_cam["mode"]!r} (pilih: {", ".join(CAMERA_MODES)}).')
    if _cam["mode"] == "rtsp" and not str(_cam.get("rtsp_url", "")).lower().startswith(("rtsp://", "rtsps://")):
        raise ImproperlyConfigured(f'Kamera {_cam["id"]!r} bermode rtsp: rtsp_url (PS_RTSP_URL) harus diawali rtsp:// atau rtsps://.')
    if _cam["mode"] == "m3u8" and not str(_cam.get("url", "")).lower().startswith(("http://", "https://")):
        raise ImproperlyConfigured(f'Kamera {_cam["id"]!r} bermode m3u8: url (PS_STREAM_URL) harus diawali http:// atau https://.')
CAMERAS = _cameras

# Folder keluaran HLS (mis. dari MediaMTX/ffmpeg eksternal untuk mode "hls"), disajikan di /hls/.
HLS_ROOT = _path(env_str("PS_HLS_ROOT", "hls"))

# --- Video RTSP -> MJPEG (mode "rtsp") ----------------------------------------------
# Server membaca stream dengan OpenCV lalu mengirim JPEG ke browser. Pembaca dihentikan bila tak ada
# penonton selama STREAM_IDLE_SECONDS, kecuali kamera itu berdeteksi (selalu menyala).
_transport = env_str("PS_RTSP_TRANSPORT", "tcp")  # tcp lebih andal; udp hanya bila jaringan mendukung
if _transport not in ("tcp", "udp"):
    raise ImproperlyConfigured("PS_RTSP_TRANSPORT harus tcp atau udp.")
STREAM = {
    "transport": _transport,
    "max_width": env_int("PS_STREAM_MAX_WIDTH", 1280),       # frame lebih lebar diperkecil sebelum dikirim
    "jpeg_quality": env_int("PS_STREAM_JPEG_QUALITY", 80),
    "max_fps": env_float("PS_STREAM_MAX_FPS", 15.0),         # batas kirim ke browser (pembacaan tetap penuh)
    "idle_stop_seconds": env_float("PS_STREAM_IDLE_SECONDS", 20.0),
}
if not 1 <= STREAM["jpeg_quality"] <= 100 or STREAM["max_width"] < 160 or STREAM["max_fps"] <= 0:
    raise ImproperlyConfigured("PS_STREAM_JPEG_QUALITY harus 1-100, PS_STREAM_MAX_WIDTH minimal 160, PS_STREAM_MAX_FPS > 0.")

# --- Model deteksi (berjalan di dalam proses Django, per kamera rtsp) -------------------
# Frame dari pembaca video ditawarkan ke pipeline deteksi (thread terpisah); hasilnya digambar di video
# dan dikirim lewat /api/live/. Aktif lewat PS_DETECT=true atau "detect": true di PS_CAMERAS (hanya mode rtsp).
# Kamera berdeteksi dinyalakan sejak `runserver` mulai.
DETECT_DEFAULT = env_bool("PS_DETECT", False)
DETECTOR = {
    "model": env_str("PS_DETECTOR_MODEL", "yolo11n.pt"),
    "device": env_str("PS_DETECTOR_DEVICE", ""),          # "" = otomatis, cpu, 0 (GPU NVIDIA; butuh PyTorch CUDA)
    "conf": env_float("PS_DETECTOR_CONF", 0.35),
    "imgsz": env_int("PS_DETECTOR_IMGSZ", 640),
    "nms_iou": env_float("PS_DETECTOR_NMS_IOU", 0.5),       # khusus model .onnx (Ultralytics memakai NMS bawaan)
    "fps": env_float("PS_DETECTOR_FPS", 5.0),             # batas frame diproses per detik
    "tracker": env_str("PS_DETECTOR_TRACKER", "bytetrack.yaml"),
    "calibration_dir": _path(env_str("PS_CALIBRATION_DIR", "calibration")),
    "state_dir": _path(env_str("PS_STATE_DIR", "data/analytics")),  # hitungan harian & dwell
}
if not 0 < DETECTOR["nms_iou"] < 1:
    raise ImproperlyConfigured("PS_DETECTOR_NMS_IOU harus di antara 0 dan 1.")
if not 0 < DETECTOR["conf"] < 1:
    raise ImproperlyConfigured("PS_DETECTOR_CONF harus di antara 0 dan 1.")
if DETECTOR["imgsz"] < 32 or DETECTOR["fps"] <= 0:
    raise ImproperlyConfigured("PS_DETECTOR_IMGSZ minimal 32 dan PS_DETECTOR_FPS harus > 0.")
for _cam in CAMERAS:
    if _cam.get("detect") and _cam["mode"] not in SERVER_MODES:
        raise ImproperlyConfigured(f'Kamera {_cam["id"]!r}: "detect" hanya didukung untuk mode rtsp atau m3u8.')
    _cam["detect"] = bool(_cam.get("detect", DETECT_DEFAULT)) and _cam["mode"] in SERVER_MODES

# Boleh mengubah zona/garis hitung dari halaman Pengaturan? Aplikasi ini belum punya login, jadi matikan
# (false) bila dashboard bisa dijangkau pihak lain; berkas calibration/<id>.json tetap bisa disunting manual.
SETTINGS_EDITABLE = env_bool("PS_SETTINGS_EDITABLE", True)

# Selang pembaruan panel di halaman (milidetik); dibatasi 1000-60000.
PANEL_REFRESH_MS = max(1000, min(60000, env_int("PS_PANEL_REFRESH_MS", 5000)))

# Kamera yang ditambah lewat halaman Pengaturan disimpan di sini (berisi URL RTSP beserta kata sandinya, jadi
# jangan dibagikan/di-commit; folder data/ sudah ada di .gitignore). Kamera dari .env tetap berlaku dan tidak bisa dihapus dari UI.
CAMERAS_FILE = _path(env_str("PS_CAMERAS_FILE", "data/cameras.json"))

# Pengaturan model dari UI disimpan di MODEL_SETTINGS_FILE (menimpa nilai PS_DETECTOR_* di atas); pilihan model
# diambil dari MODELS_DIR (berkas .onnx / .pt). Hapus MODEL_SETTINGS_FILE (atau tombol "Kembalikan bawaan") untuk memakai .env lagi.
MODELS_DIR = _path(env_str("PS_MODELS_DIR", "models"))
MODEL_SETTINGS_FILE = _path(env_str("PS_MODEL_SETTINGS_FILE", "data/model.json"))

# --- File statis --------------------------------------------------------------
STATIC_URL = env_str("DJANGO_STATIC_URL", "static/")
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
