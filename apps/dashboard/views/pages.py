"""Halaman HTML: Stream, Analisis, Pengaturan."""
from django.conf import settings
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from ..services import cameras
from ..services import panels as panel_svc


def _ctx(request, page, **extra):
    """Konteks umum halaman: kamera aktif, rentang, tab kamera, dan selang pembaruan panel."""
    camera_id = panel_svc.pick_camera(request.GET.get("camera", ""))
    period = panel_svc.clean_range(request.GET.get("range"))
    ctx = panel_svc.build(camera_id, period)
    ctx.update(page=page, refresh_ms=settings.PANEL_REFRESH_MS, editable=settings.SETTINGS_EDITABLE)
    ctx.update(extra)
    return ctx


def _analysis_data(request):
    camera_id = panel_svc.pick_camera(request.GET.get("camera", ""))
    period = panel_svc.clean_range(request.GET.get("range"))
    return {
        "kpi": panel_svc.kpi(period), "traffic": panel_svc.traffic(period), "demo": panel_svc.demographics(period),
        "queue": panel_svc.queue(), "dwell": panel_svc.dwell(camera_id or None), "heat": panel_svc.heatmap(period),
    }


@require_GET
def index(request):
    return redirect("dashboard:stream")


@require_GET
@ensure_csrf_cookie  # dialog Tambah kamera / Kalibrasi menyimpan lewat POST
def stream_page(request):
    """Halaman Stream: video langsung + hasil deteksi, dengan dialog tambah kamera dan kalibrasi."""
    return render(request, "dashboard/stream.html", _ctx(request, "stream"))


@require_GET
def analysis_page(request):
    """Halaman Analisis: KPI, grafik, dwell time, heatmap."""
    return render(request, "dashboard/analysis.html", _ctx(request, "analysis", **_analysis_data(request)))


@require_GET
@ensure_csrf_cookie  # JS membaca cookie csrftoken untuk menyimpan zona
def settings_page(request):
    """Halaman Pengaturan: editor zona dan garis hitung."""
    cams = [c for c in cameras.all_cameras() if c["mode"] in cameras.SERVER_MODES]
    detect_cams = [{"id": c["id"], "name": c.get("name", c["id"]), "detect": c.get("detect", False)} for c in cams]
    return render(request, "dashboard/settings.html", _ctx(request, "settings", server_cameras=detect_cams))
