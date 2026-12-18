"""View untuk video langsung: konfigurasi kamera, hasil deteksi, dan penyaji berkas HLS."""
from django.conf import settings
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_GET
from django.views.static import serve

from .services import detections, rtsp_relay


def _public(cam):
    """Field kamera yang aman dikirim ke browser. URL RTSP/kredensial TIDAK pernah ikut."""
    base = {"id": cam["id"], "name": cam.get("name", cam["id"]), "mode": cam["mode"]}
    if cam["mode"] == "rtsp":
        # Diputar sebagai HLS hasil relay ffmpeg.
        url = reverse("dashboard:hls_file", kwargs={"path": f"{cam['id']}/index.m3u8"})
        return {**base, "playback": "hls", "url": url}
    return {**base, "playback": cam["mode"], "url": cam.get("url", "")}


def _pick(request):
    cams = settings.CAMERAS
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
    if cam["mode"] == "rtsp":
        rtsp_relay.ensure(cam)  # mulai ffmpeg sejak konfigurasi dimuat
    return JsonResponse({
        "cameras": [{"id": c["id"], "name": c.get("name", c["id"]), "mode": c["mode"]} for c in cams],
        "camera": _public(cam),
        **detections.get_config(cam),
    })


@require_GET
def live_frame(request):
    cam, _ = _pick(request)
    try:
        since = float(request.GET["since"]) if "since" in request.GET else None
    except ValueError:
        since = None
    data = detections.get_frame(cam, since=since)
    if cam["mode"] == "rtsp":
        data["stream"] = rtsp_relay.ensure(cam)  # {"state": starting|running|error|stopped, "error": ...}
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def hls_file(request, path):
    """Menyajikan keluaran HLS dari settings.HLS_ROOT untuk pengembangan.

    Hanya .m3u8 dan .ts yang disajikan (bukan ffmpeg.pid dsb.). Di produksi, sajikan folder ini lewat
    nginx/Caddy dan lindungi dengan autentikasi.
    """
    if not path.endswith((".m3u8", ".ts")):
        raise Http404("Berkas tidak ditemukan")
    rtsp_relay.touch(path.split("/", 1)[0])
    response = serve(request, path, document_root=settings.HLS_ROOT)
    response["Cache-Control"] = "no-store" if path.endswith(".m3u8") else "max-age=30"
    return response
