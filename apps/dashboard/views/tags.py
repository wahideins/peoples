"""Tanda peran Owner/Staff pada orang yang sedang terlacak: POST /api/tags/<kamera>/ {id, role, label}.

Tanda berlaku selama track itu terlihat; saat orang hilang dari pandangan tandanya ikut hilang.
Orang berlabel Owner/Staff tidak dihitung sebagai pengunjung (masuk/keluar, antrean, dwell).
"""
import json

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from ..detection.manager import get_detection_manager
from ..services import cameras

MAX_BODY = 1024
ROLES = ("auto", "visitor", "staff", "owner")


def _err(message, status=400):
    return JsonResponse({"error": message}, status=status)


@require_POST
def api_tag(request, code):
    if not settings.SETTINGS_EDITABLE:
        return _err("Pengaturan dikunci (PS_SETTINGS_EDITABLE=false).", 403)
    cam = next((c for c in cameras.all_cameras() if c["id"] == code), None)
    if cam is None or cam["mode"] not in cameras.SERVER_MODES or not cam.get("detect"):
        return _err("Kamera tidak ditemukan atau deteksi tidak aktif.", 404)
    if len(request.body) > MAX_BODY:
        return _err("Data terlalu besar.", 413)
    try:
        data = json.loads(request.body.decode("utf-8"))
        tid = data["id"]
        role = data.get("role", "auto")
        label = data.get("label", "")
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, AttributeError):
        return _err("Isi permintaan tidak valid.")
    if not isinstance(tid, int) or isinstance(tid, bool) or role not in ROLES or not isinstance(label, str):
        return _err("Isi permintaan tidak valid.")
    pipeline = get_detection_manager().get(cam["id"])
    if pipeline is None:
        return _err("Deteksi belum berjalan.", 409)
    try:
        ok = pipeline.analytics.set_tag(tid, role, label)
    except ValueError as exc:
        return _err(str(exc), 400)
    if not ok:
        return _err("Orang ini sudah tidak terlacak.", 404)
    return JsonResponse({"ok": True, "id": tid, "role": role})
