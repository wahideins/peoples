"""Daftar kamera: kamera dari .env (tetap) ditambah kamera yang dikelola lewat halaman Pengaturan.

Kamera UI disimpan di settings.CAMERAS_FILE (JSON, izin 0600, ditulis atomik). URL RTSP beserta kata sandinya
hanya ada di server: `summary()` menghasilkan alamat tanpa kredensial untuk browser.
"""
import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
from urllib.parse import parse_qsl, quote, unquote, urlsplit, urlunsplit

from django.conf import settings

from . import stream_options

MODES = ("demo", "rtsp", "m3u8", "hls", "mjpeg")
SERVER_MODES = ("rtsp", "m3u8")  # server yang membuka stream (OpenCV) dan menyajikannya sebagai MJPEG; bisa dideteksi
_SCHEMES = {"rtsp": ("rtsp://", "rtsps://"), "m3u8": ("http://", "https://")}
MAX_CAMERAS = 32
_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
_lock = threading.RLock()
_cache = {"mtime": None, "items": []}


_BLOCKED_HOSTNAMES = {"metadata.google.internal"}


def check_host(host):
    """Tolak tujuan yang jelas berbahaya: link-local (termasuk endpoint metadata cloud 169.254.169.254),
    multicast, 0.0.0.0, dan alamat cadangan. Alamat LAN (10.x, 192.168.x) dan localhost diizinkan karena CCTV memang di sana."""
    if host.lower() in _BLOCKED_HOSTNAMES:
        raise CameraError("Alamat host tidak diizinkan.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        try:  # bentuk IPv4 tak lazim ("2852039166", "0xA9FEA9FE") tetap diterjemahkan resolver OS menjadi IP
            address = ipaddress.ip_address(socket.inet_ntoa(socket.inet_aton(host)))
        except (OSError, ValueError):
            return  # nama host biasa
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if address.is_link_local or address.is_multicast or address.is_unspecified or address.is_reserved:
        raise CameraError("Alamat host tidak diizinkan (link-local, multicast, atau cadangan).")


class CameraError(ValueError):
    """Masukan kamera tidak valid (pesan aman ditampilkan ke pengguna)."""


# --- baca -----------------------------------------------------------------
def _read_file():
    path = settings.CAMERAS_FILE
    try:
        mtime = os.stat(path).st_mtime_ns
    except FileNotFoundError:
        return []
    with _lock:
        if _cache["mtime"] == mtime:
            return _cache["items"]
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            items = [c for c in data.get("cameras", []) if isinstance(c, dict) and _ID.fullmatch(str(c.get("id", "")))]
        except (OSError, ValueError, AttributeError):
            items = []
        _cache.update(mtime=mtime, items=items)
        return items


def all_cameras():
    """Kamera .env lalu kamera UI. Tiap elemen salinan baru; kunci "source" = "env" | "ui"."""
    env_ids = {c["id"] for c in settings.CAMERAS}
    out = [{**c, "source": "env"} for c in settings.CAMERAS]
    for c in _read_file():
        if c["id"] in env_ids or c.get("mode") not in MODES:
            continue
        cam = {**c, "source": "ui"}
        cam["detect"] = bool(cam.get("detect", settings.DETECT_DEFAULT)) and cam["mode"] in SERVER_MODES
        out.append(cam)
    return out


def get(camera_id):
    return next((c for c in all_cameras() if c["id"] == camera_id), None)


# --- tampil aman ----------------------------------------------------------
def source_url(cam):
    """URL sumber yang dibuka server (RTSP atau m3u8). Rahasia: jangan kirim ke browser."""
    return (cam.get("rtsp_url") if cam.get("mode", "rtsp") == "rtsp" else cam.get("url")) or ""


def mask_url(url):
    """Buang user:password, query (sering memuat token), dan fragmen dari URL."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    netloc = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit(parts._replace(netloc=netloc, query="", fragment=""))


def has_credentials(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return "@" in parts.netloc or bool(parts.query)


def scrub(text, cam):
    """Buang URL, kata sandi, dan query (token) kamera dari teks pesan galat."""
    url = source_url(cam)
    secrets = [url]
    try:
        parts = urlsplit(url)
        for v in (parts.password, parts.password and unquote(parts.password), parts.query):
            if v:
                secrets.append(v)
        secrets += [v for _, v in parse_qsl(parts.query) if len(v) >= 4]  # nilai token di query
    except ValueError:
        pass
    for secret in sorted(filter(None, secrets), key=len, reverse=True):
        text = text.replace(secret, "***")
    return text


def summary(cam):
    """Field kamera untuk browser (tanpa kredensial)."""
    raw = source_url(cam) if cam["mode"] in SERVER_MODES else cam.get("url", "")
    return {
        "id": cam["id"], "name": cam.get("name", cam["id"]), "mode": cam["mode"], "source": cam.get("source", "env"),
        "detect": bool(cam.get("detect")), "address": mask_url(raw or ""), "has_credentials": has_credentials(raw or ""),
        "server": cam["mode"] in SERVER_MODES,
        "stream": stream_options.overrides(cam) if cam["mode"] in SERVER_MODES else {},
    }


# --- validasi & tulis ---------------------------------------------------------
def _slug(name):
    base = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:30] or "kamera"
    return base


def _new_id(name, taken):
    base, n, cid = _slug(name), 1, None
    cid = base
    while cid in taken:
        n += 1
        cid = f"{base}-{n}"
    return cid


def build(data, existing=None):
    """Validasi masukan form dan kembalikan dict kamera yang siap disimpan.

    `existing`: kamera UI yang sedang diubah. URL kosong = pertahankan URL lama; username/password hanya
    dipakai bila diisi (password kosong dengan username sama = pertahankan password lama).
    """
    if not isinstance(data, dict):
        raise CameraError("Data kamera tidak valid.")
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 60:
        raise CameraError("Nama kamera wajib diisi (maks. 60 karakter).")
    mode = str(data.get("mode") or (existing or {}).get("mode") or "")
    if mode not in MODES:
        raise CameraError("Mode harus salah satu dari: " + ", ".join(MODES) + ".")
    cam = {"id": (existing or {})["id"] if existing else None, "name": name, "mode": mode}
    url = str(data.get("url") or "").strip()
    if len(url) > 1000 or any(ch in url for ch in "\r\n\t "):
        raise CameraError("Alamat tidak valid (terlalu panjang atau mengandung spasi).")
    old = ((existing or {}).get("rtsp_url" if mode == "rtsp" else "url", "") if existing and existing.get("mode") == mode else "")

    if mode == "demo":
        pass
    elif mode in SERVER_MODES:
        if not url:
            url = old
        if not url.lower().startswith(_SCHEMES[mode]):
            raise CameraError("Alamat RTSP harus diawali rtsp:// atau rtsps://." if mode == "rtsp"
                              else "Alamat m3u8 harus diawali http:// atau https://.")
        try:
            parts = urlsplit(url)
            host = parts.hostname
            parts.port  # noqa: B018  (memicu ValueError bila port salah)
        except ValueError:
            raise CameraError("Alamat tidak valid.") from None
        if not host:
            raise CameraError("Alamat harus memuat nama host atau IP.")
        check_host(host)
        user = str(data.get("username") or "").strip()
        password = str(data.get("password") or "")
        if user:
            if not password and old and urlsplit(old).username and unquote(urlsplit(old).username) == user:
                password = unquote(urlsplit(old).password or "")
            hostport = parts.netloc.rsplit("@", 1)[-1]
            auth = quote(user, safe="") + (":" + quote(password, safe="") if password else "")
            url = urlunsplit(parts._replace(netloc=f"{auth}@{hostport}"))
        cam["rtsp_url" if mode == "rtsp" else "url"] = url
    else:  # hls / mjpeg: dimainkan browser; hanya alamat http(s) atau jalur lokal
        if not url:
            url = old
        if not (url.startswith(("http://", "https://")) or (mode == "hls" and url.startswith("/hls/"))):
            raise CameraError("Alamat harus diawali http:// atau https://" + (" (atau /hls/… untuk berkas lokal)." if mode == "hls" else "."))
        if has_credentials(url) and "@" in urlsplit(url).netloc:
            raise CameraError("Jangan taruh user:password di alamat mode ini: alamat dikirim ke browser.")
        cam["url"] = url
    if data.get("detect") and mode not in SERVER_MODES:
        raise CameraError("Deteksi hanya tersedia untuk kamera bermode rtsp atau m3u8.")
    if mode in SERVER_MODES:
        cam["detect"] = bool(data.get("detect"))
        try:
            options = stream_options.validate(data.get("stream"))
        except stream_options.OptionError as exc:
            raise CameraError(str(exc)) from None
        if mode != "rtsp":
            options.pop("transport", None)   # transport hanya untuk RTSP
        if options:
            cam["stream"] = options
    return cam


def _write(items):
    path = settings.CAMERAS_FILE
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"cameras": items}, fh, ensure_ascii=False, indent=2)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    _cache["mtime"] = None


def create(data):
    with _lock:
        items = list(_read_file())
        if len(items) >= MAX_CAMERAS:
            raise CameraError(f"Maksimum {MAX_CAMERAS} kamera tambahan.")
        taken = {c["id"] for c in all_cameras()}
        wanted = str(data.get("id") or "").strip() if isinstance(data, dict) else ""
        if wanted:
            if not _ID.fullmatch(wanted):
                raise CameraError('ID hanya boleh huruf, angka, "_" atau "-" (maks. 40).')
            if wanted in taken:
                raise CameraError(f"ID {wanted!r} sudah dipakai.")
        cam = build(data)
        cam["id"] = wanted or _new_id(cam["name"], taken)
        items.append(cam)
        _write(items)
        return get(cam["id"])


def update(camera_id, data):
    with _lock:
        items = list(_read_file())
        idx = next((i for i, c in enumerate(items) if c["id"] == camera_id), None)
        if idx is None:
            raise KeyError(camera_id)
        cam = build(data, existing=items[idx])
        items[idx] = cam
        _write(items)
        return get(camera_id)


def delete(camera_id):
    with _lock:
        items = list(_read_file())
        kept = [c for c in items if c["id"] != camera_id]
        if len(kept) == len(items):
            raise KeyError(camera_id)
        _write(kept)
