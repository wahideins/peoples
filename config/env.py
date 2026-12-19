"""Pemuat .env sederhana (tanpa dependensi) + helper pembaca variabel lingkungan.

Aturan:
- Variabel yang sudah ada di lingkungan proses (mis. `$env:DJANGO_DEBUG=...`) MENANG atas isi .env.
- Format baris: KEY=VALUE. Baris kosong dan yang diawali # diabaikan; "export " di depan boleh.
- Nilai boleh diapit '...' atau "..." (isi di dalam kutip dipakai apa adanya, termasuk # dan spasi).
  Tanpa kutip, komentar di akhir baris ditulis dengan spasi lalu # (KEY=nilai  # komentar).
- Berkas dibaca sebagai UTF-8 (BOM dari editor Windows diabaikan).
"""
import json
import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def parse_dotenv(text):
    """Ubah teks .env menjadi dict."""
    values = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ImproperlyConfigured(f".env baris {number}: format harus KEY=VALUE (ditemukan: {raw!r})")
        if value[:1] in ("'", '"'):
            end = value.find(value[0], 1)
            if end == -1:
                raise ImproperlyConfigured(f".env baris {number}: tanda kutip pembuka tanpa penutup untuk {key}")
            value = value[1:end]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        values[key] = value
    return values


def load_dotenv(path):
    """Muat berkas .env ke os.environ tanpa menimpa variabel yang sudah ada. Berkas hilang = diabaikan."""
    path = Path(path)
    if not path.is_file():
        return False
    for key, value in parse_dotenv(path.read_text(encoding="utf-8-sig")).items():
        os.environ.setdefault(key, value)
    return True


def env_str(name, default=None, required=False):
    value = os.environ.get(name)
    if value is None or value == "":
        if required:
            raise ImproperlyConfigured(
                f"Variabel {name} wajib diisi. Salin .env.example menjadi .env lalu isi nilainya."
            )
        return default
    return value


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ImproperlyConfigured(f"{name} harus bernilai true/false (diterima: {value!r}).")


def env_int(name, default=None):
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} harus berupa bilangan bulat (diterima: {value!r}).") from exc


def env_float(name, default=None):
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    try:
        return float(value.strip())
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} harus berupa angka (diterima: {value!r}).") from exc


def env_list(name, default=None):
    """Daftar dipisah koma; elemen kosong dibuang."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


def env_json(name, default=None):
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ImproperlyConfigured(f"{name} bukan JSON yang valid: {exc}") from exc
