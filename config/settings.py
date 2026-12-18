"""Pengaturan Django untuk PeopleSense (tahap front-end).

Semua nilai yang bergantung pada lingkungan dibaca dari berkas .env di folder proyek
(lihat .env.example) atau dari variabel lingkungan proses. Yang tetap di kode hanyalah
struktur aplikasi (INSTALLED_APPS, MIDDLEWARE, TEMPLATES, dst.), karena itu bukan konfigurasi
per-lingkungan.
"""
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .env import env_bool, env_json, env_list, env_str, load_dotenv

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
#       "hls"   -> stream HLS (.m3u8), mis. hasil ffmpeg/MediaMTX dari RTSP kamera
#       "mjpeg" -> stream MJPEG (latensi rendah)
# Browser TIDAK bisa memutar RTSP langsung; url di sini adalah alamat HLS/MJPEG hasil konversi,
# jangan isi dengan URL RTSP berisi kata sandi.
# Satu kamera: PS_CAMERA_NAME, PS_STREAM_MODE, PS_STREAM_URL.
# Banyak kamera: PS_CAMERAS berisi daftar JSON dan menggantikan tiga variabel di atas.
_cameras = env_json("PS_CAMERAS")
if _cameras is None:
    _cameras = [
        {
            "id": "cam1",
            "name": env_str("PS_CAMERA_NAME", "Kamera Pintu Utama"),
            "mode": env_str("PS_STREAM_MODE", "demo"),
            "url": env_str("PS_STREAM_URL", ""),
        }
    ]
if not (isinstance(_cameras, list) and _cameras and all(isinstance(c, dict) and "id" in c for c in _cameras)):
    raise ImproperlyConfigured('PS_CAMERAS harus berupa daftar JSON tidak kosong, tiap elemen berisi "id".')
CAMERAS = _cameras

# Folder keluaran ffmpeg/MediaMTX yang disajikan di /hls/ (lihat README).
HLS_ROOT = _path(env_str("PS_HLS_ROOT", "hls"))

# --- File statis --------------------------------------------------------------
STATIC_URL = env_str("DJANGO_STATIC_URL", "static/")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
