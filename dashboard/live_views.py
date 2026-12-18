"""View untuk video langsung: konfigurasi kamera, hasil deteksi, dan penyaji berkas HLS."""
from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_GET
from django.views.static import serve

from .services import detections

VALID_MODES = ("demo", "hls", "mjpeg")


def _cameras():
    """Daftar kamera dari settings.CAMERAS; hanya field aman yang dikirim ke browser."""
    cams = []
    for c in settings.CAMERAS:
        mode = c.get("mode", "demo")
        cams.append({
            "id": str(c["id"]),
            "name": c.get("name", str(c["id"])),
            "mode": mode if mode in VALID_MODES else "demo",
            "url": c.get("url", ""),
        })
    return cams


def _pick(request):
    cams = _cameras()
    wanted = request.GET.get("camera")
    if not wanted:
        return cams[0], cams
    for c in cams:
        if c["id"] == wanted:
            return c, cams
    raise Http404("Kamera tidak ditemukan")


@require_GET
def live_config(request):
    cam, cams = _pick(request)
    return JsonResponse({
        "cameras": [{"id": c["id"], "name": c["name"], "mode": c["mode"]} for c in cams],
        "camera": cam,
        **detections.get_config(cam),
    })


@require_GET
def live_frame(request):
    cam, _ = _pick(request)
    try:
        since = float(request.GET["since"]) if "since" in request.GET else None
    except ValueError:
        since = None
    response = JsonResponse(detections.get_frame(cam, since=since))
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def hls_file(request, path):
    """Menyajikan keluaran HLS (ffmpeg/MediaMTX) dari settings.HLS_ROOT untuk pengembangan.

    Di produksi, sajikan folder ini lewat nginx/Caddy (atau gateway streaming) dan isi URL kamera
    dengan alamat tersebut.
    """
    response = serve(request, path, document_root=settings.HLS_ROOT)
    response["Cache-Control"] = "no-store" if path.endswith(".m3u8") else "max-age=30"
    return response
