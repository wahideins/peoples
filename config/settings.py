"""Pengaturan Django untuk PeopleSense (tahap front-end)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Ganti SECRET_KEY dan matikan DEBUG sebelum dipakai di produksi.
SECRET_KEY = "dev-only-ganti-saat-produksi"
DEBUG = True
ALLOWED_HOSTS = []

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

# Tahap ini belum memakai database; konfigurasi default disiapkan untuk tahap backend.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "id"
TIME_ZONE = "Asia/Jakarta"
USE_I18N = True
USE_TZ = True

# --- Video langsung -----------------------------------------------------------
# mode: "demo"  -> adegan simulasi + deteksi simulasi (tanpa kamera)
#       "hls"   -> stream HLS (.m3u8), mis. hasil ffmpeg/MediaMTX dari RTSP kamera
#       "mjpeg" -> stream MJPEG (latensi rendah)
# Browser TIDAK bisa memutar RTSP langsung; url di sini adalah alamat HLS/MJPEG hasil konversi,
# jangan isi dengan URL RTSP berisi kata sandi.
# Contoh lewat environment (PowerShell):
#   $env:PS_STREAM_MODE="hls"; $env:PS_STREAM_URL="/hls/cam1/index.m3u8"; python manage.py runserver
CAMERAS = [
    {
        "id": "cam1",
        "name": os.environ.get("PS_CAMERA_NAME", "Kamera Pintu Utama"),
        "mode": os.environ.get("PS_STREAM_MODE", "demo"),
        "url": os.environ.get("PS_STREAM_URL", ""),
    },
    # {"id": "cam2", "name": "Area Kasir", "mode": "mjpeg", "url": "http://192.168.1.50:8081/video"},
]

# Folder keluaran ffmpeg/MediaMTX yang disajikan di /hls/ (lihat README).
HLS_ROOT = BASE_DIR / "hls"

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
