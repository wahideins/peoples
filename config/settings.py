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
    "dashboard",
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
        "DIRS": [],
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
#       "rtsp"  -> kamera RTSP; server menjalankan ffmpeg (RTSP -> HLS), browser memutar HLS-nya
#       "hls"   -> stream HLS (.m3u8) yang sudah ada, mis. dari MediaMTX/go2rtc
#       "mjpeg" -> stream MJPEG (latensi rendah)
# Browser TIDAK bisa memutar RTSP langsung. Pada mode "rtsp", URL RTSP (beserta kata sandinya)
# hanya dipakai server dan tidak pernah dikirim ke browser.
# Satu kamera: PS_CAMERA_NAME, PS_STREAM_MODE, PS_STREAM_URL (hls/mjpeg) atau PS_RTSP_URL (rtsp).
# Banyak kamera: PS_CAMERAS berisi daftar JSON dan menggantikan variabel-variabel di atas.
CAMERA_MODES = ("demo", "rtsp", "hls", "mjpeg")

_cameras = env_json("PS_CAMERAS")
if _cameras is None:
    _cameras = [
        {
            "id": "cam1",
            "name": env_str("PS_CAMERA_NAME", "Kamera Pintu Utama"),
            "mode": env_str("PS_STREAM_MODE", "demo"),
            "url": env_str("PS_STREAM_URL", ""),
            "rtsp_url": env_str("PS_RTSP_URL", ""),
            "detect_url": env_str("PS_DETECT_URL", ""),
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
    if "detect" in _cam:
        _cam["detect"] = bool(_cam["detect"])
    if _cam.get("detect_url") and not isinstance(_cam["detect_url"], str):
        raise ImproperlyConfigured(f'Kamera {_cam["id"]!r}: "detect_url" harus berupa teks.')
    if _cam.get("codec") not in (None, "", "copy", "libx264") or _cam.get("transport") not in (None, "", "tcp", "udp"):
        raise ImproperlyConfigured(f'Kamera {_cam["id"]!r}: "codec" harus copy/libx264 dan "transport" harus tcp/udp.')
CAMERAS = _cameras

# --- Model deteksi (worker terpisah: python manage.py run_detector) -------------
# Detektor membaca video langsung dari kamera (bukan dari HLS), menjalankan YOLO + pelacak,
# lalu Django mengambil hasilnya lewat HTTP lokal. Aktif per kamera lewat PS_DETECT=true
# atau kunci "detect": true di PS_CAMERAS. Kamera bermode "demo" tidak memakai model.
DETECT_DEFAULT = env_bool("PS_DETECT", False)
DETECTOR = {
    "model": env_str("PS_DETECTOR_MODEL", "yolo11n.pt"),
    "device": env_str("PS_DETECTOR_DEVICE", ""),          # "", cpu, 0 (GPU), dst.
    "conf": env_float("PS_DETECTOR_CONF", 0.35),
    "imgsz": env_int("PS_DETECTOR_IMGSZ", 640),
    "fps": env_float("PS_DETECTOR_FPS", 5.0),             # batas frame yang diproses per detik
    "tracker": env_str("PS_DETECTOR_TRACKER", "bytetrack.yaml"),
    "host": env_str("PS_DETECTOR_HOST", "127.0.0.1"),
    "port": env_int("PS_DETECTOR_PORT", 8765),
    "calibration_dir": _path(env_str("PS_CALIBRATION_DIR", "calibration")),
}
if not 0 < DETECTOR["conf"] < 1:
    raise ImproperlyConfigured("PS_DETECTOR_CONF harus di antara 0 dan 1.")
if DETECTOR["imgsz"] < 32 or DETECTOR["fps"] <= 0:
    raise ImproperlyConfigured("PS_DETECTOR_IMGSZ minimal 32 dan PS_DETECTOR_FPS harus > 0.")
if not 1 <= DETECTOR["port"] <= 65535:
    raise ImproperlyConfigured("PS_DETECTOR_PORT harus 1-65535.")
for _cam in CAMERAS:
    _cam["detect"] = _cam.get("detect", DETECT_DEFAULT) and _cam["mode"] != "demo"
    if _cam["detect"]:
        _src = _cam.get("detect_url") or _cam.get("rtsp_url") or _cam.get("url")
        if not _src:
            raise ImproperlyConfigured(
                f'Kamera {_cam["id"]!r}: detect aktif tetapi tidak ada sumber video (isi PS_DETECT_URL atau PS_RTSP_URL).'
            )
        _cam["detect_source"] = _src

# Folder keluaran HLS (hasil relay RTSP atau ffmpeg/MediaMTX eksternal), disajikan di /hls/.
HLS_ROOT = _path(env_str("PS_HLS_ROOT", "hls"))

# Relay RTSP -> HLS (mode "rtsp"). Bisa ditimpa per kamera lewat kunci "codec" dan "transport" di PS_CAMERAS.
FFMPEG_PATH = env_str("PS_FFMPEG_PATH", "ffmpeg")
# tcp lebih andal lewat jaringan/tunnel; udp hanya bila kamera/jaringan mendukung.
RTSP_TRANSPORT = env_str("PS_RTSP_TRANSPORT", "tcp")
# copy = salin H.264 apa adanya (ringan, tanpa encode ulang). libx264 = encode ulang (wajib untuk kamera H.265).
RTSP_CODEC = env_str("PS_RTSP_CODEC", "copy")
# ffmpeg dihentikan bila tidak ada yang menonton selama sekian detik (0 = jangan dihentikan).
RTSP_IDLE_SECONDS = env_int("PS_RTSP_IDLE_SECONDS", 60)
if RTSP_TRANSPORT not in ("tcp", "udp"):
    raise ImproperlyConfigured("PS_RTSP_TRANSPORT harus tcp atau udp.")
if RTSP_CODEC not in ("copy", "libx264"):
    raise ImproperlyConfigured("PS_RTSP_CODEC harus copy atau libx264.")

# --- File statis --------------------------------------------------------------
STATIC_URL = env_str("DJANGO_STATIC_URL", "static/")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
