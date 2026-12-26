"""API kelola kamera dari halaman Pengaturan. URL RTSP dan kata sandi tidak pernah dikirim ke browser."""
import json
import logging
import threading

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from .. import runtime
from ..detection import state as state_store
from ..detection.manager import get_detection_manager
from ..services import cameras, stream_options
from ..streaming import get_manager
from ..streaming.capture import CaptureUnavailable, open_capture
from ..streaming.config import StreamConfig

LOG = logging.getLogger(__name__)
MAX_BODY = 8 * 1024
_probe_lock = threading.Lock()  # uji koneksi satu per satu: cegah server dipakai memindai jaringan beramai-ramai


def _err(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _body(request):
    if not settings.SETTINGS_EDITABLE:
        return None, _err("Pengaturan dikunci (PS_SETTINGS_EDITABLE=false).", 403)
    raw = request.body
    if len(raw) > MAX_BODY:
        return None, _err("Data terlalu besar.", 413)
    try:
        return json.loads(raw.decode("utf-8")), None
    except (UnicodeDecodeError, ValueError):
        return None, _err("Isi permintaan bukan JSON yang valid.")


def _stop(camera_id):
    get_detection_manager().remove(camera_id)
    get_manager().stop(camera_id)


def _start_if_needed(cam):
    """Kamera berdeteksi dinyalakan segera agar penghitungan tidak menunggu ada penonton."""
    if cam["mode"] in cameras.SERVER_MODES and cam.get("detect"):
        try:
            runtime.ensure_camera(cam)
        except Exception:  # noqa: BLE001
            LOG.exception("Gagal menyalakan kamera %s", cam["id"])


def _listing():
    return {"editable": bool(settings.SETTINGS_EDITABLE), "stream_defaults": stream_options.defaults(),
            "cameras": [cameras.summary(c) for c in cameras.all_cameras()]}


@require_http_methods(["GET", "POST"])
def api_cameras(request):
    if request.method == "GET":
        response = JsonResponse(_listing())
        response["Cache-Control"] = "no-store"
        return response
    data, bad = _body(request)
    if bad:
        return bad
    try:
        cam = cameras.create(data)
    except cameras.CameraError as exc:
        return _err(str(exc))
    except OSError:
        return _err("Gagal menulis berkas kamera (periksa izin folder data/).", 500)
    _start_if_needed(cam)
    return JsonResponse({"ok": True, "camera": cameras.summary(cam), **_listing()})


@require_http_methods(["POST", "DELETE"])
def api_camera_detail(request, code):
    """POST = ubah, DELETE = hapus. Hanya kamera yang dibuat lewat UI; kamera dari .env diubah di .env."""
    cam = cameras.get(code)
    if cam is None:
        return _err("Kamera tidak ditemukan.", 404)
    if cam["source"] != "ui":
        return _err("Kamera ini berasal dari .env; ubah atau hapus di berkas .env.", 403)
    if request.method == "DELETE":
        if not settings.SETTINGS_EDITABLE:
            return _err("Pengaturan dikunci (PS_SETTINGS_EDITABLE=false).", 403)
        try:
            cameras.delete(code)
        except KeyError:
            return _err("Kamera tidak ditemukan.", 404)
        except OSError:
            return _err("Gagal menulis berkas kamera.", 500)
        _stop(code)
        state_store.delete(settings.DETECTOR["state_dir"], code)
        return JsonResponse({"ok": True, **_listing()})
    data, bad = _body(request)
    if bad:
        return bad
    try:
        new = cameras.update(code, data)
    except cameras.CameraError as exc:
        return _err(str(exc))
    except KeyError:
        return _err("Kamera tidak ditemukan.", 404)
    except OSError:
        return _err("Gagal menulis berkas kamera.", 500)
    _stop(code)  # sumber/URL/deteksi mungkin berubah: mulai ulang dengan pengaturan baru
    _start_if_needed(new)
    return JsonResponse({"ok": True, "camera": cameras.summary(new), **_listing()})


@require_http_methods(["POST"])
def api_camera_reconnect(request, code):
    """Sambungkan ulang pembaca stream (kamera .env maupun UI). Tidak mengubah konfigurasi."""
    cam = cameras.get(code)
    if cam is None or cam["mode"] not in cameras.SERVER_MODES:
        return _err("Kamera tidak ditemukan.", 404)
    if not settings.SETTINGS_EDITABLE:
        return _err("Pengaturan dikunci (PS_SETTINGS_EDITABLE=false).", 403)
    if not get_manager().reconnect(code):  # pembaca belum jalan: nyalakan (deteksi tidak direset)
        runtime.ensure_camera(cam)
    return JsonResponse({"ok": True})


@require_http_methods(["POST"])
def api_camera_test(request):
    """Coba buka stream (RTSP atau m3u8) dan baca satu frame (maks. ~15 detik). Mode lain dibuka oleh browser."""
    data, bad = _body(request)
    if bad:
        return bad
    existing = None
    if isinstance(data, dict) and data.get("id"):
        existing = cameras.get(str(data["id"]))
        if existing is None or existing["source"] != "ui":
            existing = None
    try:
        # Kamera .env tidak ikut diuji ulang di sini; untuk kamera UI yang sudah ada, field kosong = pakai yang tersimpan.
        cam = cameras.build(data, existing=existing)
    except cameras.CameraError as exc:
        return _err(str(exc))
    if cam["mode"] not in cameras.SERVER_MODES:
        return JsonResponse({"ok": True, "tested": False, "message": "Mode ini dibuka langsung oleh browser; tidak diuji dari server."})
    if not _probe_lock.acquire(blocking=False):
        return _err("Ada uji koneksi lain yang sedang berjalan. Coba lagi sebentar.", 429)
    try:
        base = StreamConfig(transport=cam.get("stream", {}).get("transport", settings.STREAM["transport"]), open_timeout_ms=7000, read_timeout_ms=7000)
        try:
            cap = open_capture(cameras.source_url(cam), base)
        except CaptureUnavailable as exc:
            return _err(str(exc), 500)
        except Exception as exc:  # noqa: BLE001
            return JsonResponse({"ok": False, "message": cameras.scrub(f"Gagal membuka stream: {exc}", cam)})
        try:
            if not cap.isOpened():
                return JsonResponse({"ok": False, "message": "Tidak bisa terhubung. Periksa alamat, user/kata sandi, dan jalur stream (RTSP Hikvision: /Streaming/Channels/101; m3u8: pastikan playlist bisa dibuka)."})
            ok, frame = cap.read()
            if not ok or frame is None:
                return JsonResponse({"ok": False, "message": "Terhubung, tetapi tidak ada gambar yang terbaca. Coba jalur stream lain atau sub-stream."})
            h, w = frame.shape[:2]
            return JsonResponse({"ok": True, "tested": True, "message": f"Terhubung. Resolusi {w}×{h}."})
        finally:
            cap.release()
    finally:
        _probe_lock.release()
