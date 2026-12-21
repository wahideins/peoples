"""View dashboard.

Semua endpoint /api/* saat ini membaca data simulasi dari services/mock_data.py.
Untuk tahap backend: ganti pemanggilan `mock_data.*` dengan query ke database /
hasil pipeline deteksi (YOLO + tracker), format JSON-nya tidak perlu berubah.
"""
from django.http import JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .services import mock_data

VALID_PERIODS = ("today", "7d")


def _period(request):
    period = request.GET.get("period", "today")
    return period if period in VALID_PERIODS else "today"


@require_GET
def index(request):
    return render(request, "dashboard/index.html", {"zones": mock_data.ZONES})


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
    return JsonResponse(mock_data.dwell())


@require_GET
def api_heatmap(request):
    return JsonResponse(mock_data.heatmap(_period(request)))


@require_GET
def camera_stream(request):
    """MJPEG stream from the shared YOLO + ByteTrack dashboard worker."""
    from vision.web_stream import camera
    response = StreamingHttpResponse(
        camera.frames(), content_type="multipart/x-mixed-replace; boundary=frame"
    )
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response["X-Accel-Buffering"] = "no"
    return response


@require_GET
def camera_status(request):
    from vision.web_stream import camera
    camera.start()
    return JsonResponse(camera.snapshot())
