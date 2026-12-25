"""Halaman HTML: Stream, Analisis, Pengaturan."""
from django.conf import settings
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from ..services import cameras, mock_data


@require_GET
def index(request):
    return redirect("dashboard:stream")


@require_GET
@ensure_csrf_cookie  # dialog Tambah kamera / Kalibrasi menyimpan lewat POST
def stream_page(request):
    """Halaman Stream: video langsung + hasil deteksi, dengan dialog tambah kamera dan kalibrasi."""
    return render(request, "dashboard/stream.html", {"page": "stream", "editable": settings.SETTINGS_EDITABLE})


@require_GET
def analysis_page(request):
    """Halaman Analisis: KPI, grafik, dwell time, heatmap."""
    return render(request, "dashboard/analysis.html", {"page": "analysis", "zones": mock_data.ZONES})


@require_GET
@ensure_csrf_cookie  # JS membaca cookie csrftoken untuk menyimpan zona
def settings_page(request):
    """Halaman Pengaturan: editor zona dan garis hitung."""
    cams = [c for c in cameras.all_cameras() if c["mode"] in cameras.SERVER_MODES]
    return render(request, "dashboard/settings.html", {
        "page": "settings", "editable": settings.SETTINGS_EDITABLE,
        "cameras": [{"id": c["id"], "name": c.get("name", c["id"]), "detect": c.get("detect", False)} for c in cams],
    })
