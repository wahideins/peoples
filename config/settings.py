"""Pengaturan Django PeopleSense — seluruh nilai konfigurasi dibaca dari .env."""
import json
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_json(name, default):
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} harus berisi JSON yang valid: {exc}") from exc


# Keamanan dan host
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-ganti-di-env")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

# Aplikasi dan middleware (JSON array agar bisa diubah tanpa mengedit Python)
INSTALLED_APPS = env_json("DJANGO_INSTALLED_APPS", [
    "django.contrib.staticfiles",
    "dashboard",
])
MIDDLEWARE = env_json("DJANGO_MIDDLEWARE", [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
])
ROOT_URLCONF = os.getenv("DJANGO_ROOT_URLCONF", "config.urls")

# Template
_template_dirs = [str((BASE_DIR / p).resolve()) if not Path(p).is_absolute() else p
                  for p in os.getenv("DJANGO_TEMPLATE_DIRS", "").split(os.pathsep) if p]
TEMPLATES = env_json("DJANGO_TEMPLATES", [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": _template_dirs,
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
}])
WSGI_APPLICATION = os.getenv("DJANGO_WSGI_APPLICATION", "config.wsgi.application")

# Database: SQLite sebagai default; bisa diganti melalui variabel DB_*.
_db_engine = os.getenv("DB_ENGINE", "django.db.backends.sqlite3")
_db_name = os.getenv("DB_NAME", "db.sqlite3")
if _db_engine == "django.db.backends.sqlite3" and not Path(_db_name).is_absolute():
    _db_name = str(BASE_DIR / _db_name)
DATABASES = env_json("DJANGO_DATABASES", {
    "default": {
        "ENGINE": _db_engine,
        "NAME": _db_name,
        "USER": os.getenv("DB_USER", ""),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", ""),
        "PORT": os.getenv("DB_PORT", ""),
    }
})

# Bahasa, waktu, dan format
LANGUAGE_CODE = os.getenv("DJANGO_LANGUAGE_CODE", "id")
TIME_ZONE = os.getenv("DJANGO_TIME_ZONE", "Asia/Jakarta")
USE_I18N = env_bool("DJANGO_USE_I18N", True)
USE_TZ = env_bool("DJANGO_USE_TZ", True)

# File statis dan model default
STATIC_URL = os.getenv("DJANGO_STATIC_URL", "static/")
_static_root = os.getenv("DJANGO_STATIC_ROOT", "")
STATIC_ROOT = (str((BASE_DIR / _static_root).resolve()) if _static_root and not Path(_static_root).is_absolute() else _static_root) or None
DEFAULT_AUTO_FIELD = os.getenv("DJANGO_DEFAULT_AUTO_FIELD", "django.db.models.BigAutoField")
