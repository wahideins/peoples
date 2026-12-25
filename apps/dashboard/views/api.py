"""Endpoint JSON analitik (/api/*).

Data simulasi dari services/mock_data.py; dwell memakai hasil deteksi nyata bila ada.
Untuk backend penuh: ganti pemanggilan `mock_data.*`, format JSON-nya tidak perlu berubah.
"""
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from ..services import dwell as dwell_service
from ..services import mock_data

VALID_PERIODS = ("today", "7d")


def _period(request):
    period = request.GET.get("period", "today")
    return period if period in VALID_PERIODS else "today"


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
