"""View untuk video langsung: konfigurasi kamera, hasil deteksi, video MJPEG, dan penyaji berkas HLS."""
from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET
from django.views.static import serve

from . import runtime
from .services import detections
from .streaming import get_manager
from .streaming.mjpeg import CONTENT_TYPE, mjpeg_stream


def _public(cam):
    """Field kamera yang aman dikirim ke browser. URL RTSP/kredensial TIDAK pernah ikut."""
    base = {"id": cam["id"], "name": cam.get("name", cam["id"]), "mode": cam["mode"]}
    if cam["mode"] == "rtsp":
        # Server membaca RTSP (OpenCV) dan menyajikannya sebagai MJPEG; kotak deteksi sudah tergambar di frame.
        url = reverse("dashboard:camera_stream", kwargs={"code": cam["id"]})
        return {**base, "playback": "mjpeg", "url": url, "annotated": bool(cam.get("detect"))}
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
        reader = runtime.ensure_camera(cam)
        data["stream"] = runtime.stream_info(cam, reader)  # {"state": starting|running|error|stopped, "error": ...}
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def hls_file(request, path):
    """Menyajikan berkas HLS dari settings.HLS_ROOT (mis. keluaran MediaMTX/ffmpeg eksternal) untuk pengembangan.

    Hanya .m3u8 dan .ts yang disajikan. Di produksi, sajikan folder ini lewat nginx/Caddy dan lindungi dengan autentikasi.
    """
    if not path.endswith((".m3u8", ".ts")):
        raise Http404("Berkas tidak ditemukan")
    response = serve(request, path, document_root=settings.HLS_ROOT)
    response["Cache-Control"] = "no-store" if path.endswith(".m3u8") else "max-age=30"
    return response


def _rtsp_camera_or_404(code):
    for cam in settings.CAMERAS:
        if cam["id"] == code and cam["mode"] == "rtsp":
            return cam
    raise Http404("Kamera RTSP tidak ditemukan")


@require_GET
def camera_stream(request, code):
    """Video langsung (MJPEG) untuk <img>. Pembaca RTSP dimulai saat ada yang menonton (atau sejak server hidup bila deteksi aktif)."""
    cam = _rtsp_camera_or_404(code)
    reader = runtime.ensure_camera(cam)
    response = StreamingHttpResponse(mjpeg_stream(reader), content_type=CONTENT_TYPE)
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"  # cegah proxy (nginx) menahan frame
    return response


@require_GET
def camera_snapshot(request, code):
    """Satu frame JPEG terbaru (untuk thumbnail atau pengecekan cepat)."""
    cam = _rtsp_camera_or_404(code)
    reader = get_manager().get(cam["id"])
    jpeg = reader.latest_jpeg() if reader else None
    if jpeg is None:
        return HttpResponse("Belum ada frame", status=503, content_type="text/plain")
    response = HttpResponse(jpeg, content_type="image/jpeg")
    response["Cache-Control"] = "no-store"
    return response
