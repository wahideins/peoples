"""API pengaturan model deteksi (halaman Pengaturan)."""
import json
import logging

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from .. import runtime
from ..detection.manager import get_detection_manager
from ..services import cameras, model_settings
from ..streaming import get_manager

LOG = logging.getLogger(__name__)
MAX_BODY = 4 * 1024


def _err(message, status=400):
    return JsonResponse({"error": message}, status=status)


def _pipelines():
    """Status deteksi tiap kamera berdeteksi (tanpa menyalakan pipeline yang belum ada)."""
    mgr, out = get_detection_manager(), []
    for cam in cameras.all_cameras():
        if not cam.get("detect"):
            continue
        p = mgr.get(cam["id"])
        item = {"id": cam["id"], "name": cam.get("name", cam["id"]), "state": "stopped", "message": "", "fps": None, "inference_ms": None}
        if p is not None:
            st = p.status()
            item.update(state=st.state, message=st.message, fps=p.analytics.fps, inference_ms=p.analytics.inference_ms)
        out.append(item)
    return out


def _payload():
    return {
        "editable": bool(settings.SETTINGS_EDITABLE),
        "settings": model_settings.current(), "defaults": model_settings.defaults(), "overridden": model_settings.is_overridden(),
        "models": model_settings.list_models(), "runtimes": model_settings.runtimes(), "pipelines": _pipelines(),
        "models_dir": "models/",
    }


def _apply():
    """Pakai konfigurasi baru: pipeline dihentikan (hitungan tersimpan) lalu kamera berdeteksi dinyalakan lagi."""
    get_detection_manager().reconfigure(model_settings.effective())
    for cam in cameras.all_cameras():   # pembaca lama masih terikat ke pipeline yang sudah dihentikan: buka ulang
        if cam.get("detect"):
            get_manager().stop(cam["id"])
    runtime.start_all()


@require_http_methods(["GET", "POST", "DELETE"])
def api_model(request):
    if request.method == "GET":
        response = JsonResponse(_payload())
        response["Cache-Control"] = "no-store"
        return response
    if not settings.SETTINGS_EDITABLE:
        return _err("Pengaturan dikunci (PS_SETTINGS_EDITABLE=false).", 403)
    try:
        if request.method == "DELETE":
            model_settings.reset()
        else:
            if len(request.body) > MAX_BODY:
                return _err("Data terlalu besar.", 413)
            try:
                data = json.loads(request.body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                return _err("Isi permintaan bukan JSON yang valid.")
            model_settings.save(data)
    except model_settings.ModelSettingsError as exc:
        return _err(str(exc))
    except OSError:
        return _err("Gagal menulis berkas pengaturan model (periksa izin folder data/).", 500)
    _apply()
    return JsonResponse({"ok": True, **_payload()})
