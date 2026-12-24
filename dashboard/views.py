"""View dashboard.

Semua endpoint /api/* saat ini membaca data simulasi dari services/mock_data.py.
Untuk tahap backend: ganti pemanggilan `mock_data.*` dengan query ke database /
hasil pipeline deteksi (YOLO + tracker), format JSON-nya tidak perlu berubah.
"""
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from . import cameras
from .services import dwell as dwell_service
from .services import mock_data

VALID_PERIODS = ("today", "7d")


def _period(request):
    period = request.GET.get("period", "today")
    return period if period in VALID_PERIODS else "today"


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


@require_GET
def api_summary(request):
    return JsonResponse(mock_data.summary(_period(request)))


@require_GET
def api_traffic(request):
    return JsonResponse(mock_data.traffic(_period(request)))


@require_GET
def api_demographics(request):
    return JsonResponse(mock_data.demographics(_period(request)))


@require_GET
def api_queue(request):
    return JsonResponse(mock_data.queue())


@require_GET
def api_dwell(request):
    """Dwell per zona. ?camera=<id> memilih kamera berdeteksi; tanpa itu dipakai kamera berdeteksi pertama.
    Nilai nyata (source=model) berunit detik; data contoh (source=mock) berunit menit; lihat kunci `unit`."""
    response = JsonResponse(dwell_service.payload(request.GET.get("camera")))
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def api_heatmap(request):
    return JsonResponse(mock_data.heatmap(_period(request)))
