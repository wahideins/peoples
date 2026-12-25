"""View untuk video langsung: konfigurasi kamera, hasil deteksi, video MJPEG, dan penyaji berkas HLS."""
import json
import time

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods
from django.views.static import serve

from .. import runtime
from ..detection import calibration
from ..services import cameras, detections
from ..streaming import get_manager
from ..streaming.mjpeg import CONTENT_TYPE, mjpeg_stream


def _public(cam):
    """Field kamera yang aman dikirim ke browser. URL RTSP/kredensial TIDAK pernah ikut."""
    base = {"id": cam["id"], "name": cam.get("name", cam["id"]), "mode": cam["mode"], "source": cam.get("source", "env")}
    if cam["mode"] in cameras.SERVER_MODES:
        # Server membaca stream (RTSP/m3u8 via OpenCV) dan menyajikannya sebagai MJPEG; kotak deteksi sudah tergambar di frame.
        url = reverse("dashboard:camera_stream", kwargs={"code": cam["id"]})
        return {**base, "server": True, "playback": "mjpeg", "url": url, "annotated": bool(cam.get("detect"))}
    return {**base, "playback": cam["mode"], "url": cam.get("url", "")}


def _pick(request):
    cams = cameras.all_cameras()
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
        "cameras": [{"id": c["id"], "name": c.get("name", c["id"]), "mode": c["mode"], "server": c["mode"] in cameras.SERVER_MODES} for c in cams],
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
    if cam["mode"] in cameras.SERVER_MODES:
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
    for cam in cameras.all_cameras():
        if cam["id"] == code and cam["mode"] in cameras.SERVER_MODES:
            return cam
    raise Http404("Kamera (rtsp/m3u8) tidak ditemukan")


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
    """Satu frame JPEG terbaru (dipakai editor zona dan thumbnail). Menyalakan pembaca bila belum jalan."""
    cam = _rtsp_camera_or_404(code)
    reader = runtime.ensure_camera(cam)
    jpeg = reader.latest_jpeg()
    deadline = time.monotonic() + 6.0
    while jpeg is None and time.monotonic() < deadline:  # tunggu frame pertama setelah pembaca dinyalakan
        time.sleep(0.15)
        jpeg = reader.latest_jpeg()
    if jpeg is None:
        return HttpResponse("Belum ada frame dari kamera", status=503, content_type="text/plain")
    response = HttpResponse(jpeg, content_type="image/jpeg")
    response["Cache-Control"] = "no-store"
    return response


MAX_BODY = 64 * 1024


@require_http_methods(["GET", "POST"])
def api_calibration(request, code):
    """Baca/simpan garis hitung dan zona satu kamera RTSP (calibration/<id>.json).

    POST (JSON {line, zones}) divalidasi lalu ditulis atomik; pipeline memuat ulang dalam beberapa detik.
    Dikunci bila PS_SETTINGS_EDITABLE=false. Dilindungi CSRF Django; belum ada login (lihat README).
    """
    cam = _rtsp_camera_or_404(code)
    directory = settings.DETECTOR["calibration_dir"]
    editable = bool(settings.SETTINGS_EDITABLE)
    if request.method == "POST":
        if not editable:
            return JsonResponse({"error": "Pengaturan dikunci (PS_SETTINGS_EDITABLE=false)."}, status=403)
        body = request.body
        if len(body) > MAX_BODY:
            return JsonResponse({"error": "Data terlalu besar."}, status=413)
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return JsonResponse({"error": "Isi permintaan bukan JSON yang valid."}, status=400)
        try:
            value = calibration.save(directory, cam["id"], data)
        except calibration.CalibrationError as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        except OSError:
            return JsonResponse({"error": f"Gagal menulis calibration/{cam['id']}.json (periksa izin folder)."}, status=500)
        return JsonResponse({"ok": True, "camera": cam["id"], "editable": editable, **value})
    try:
        value, error = calibration.load(directory, cam["id"]), None
    except calibration.CalibrationError as exc:
        value, error = {"line": None, "zones": []}, str(exc)
    response = JsonResponse({"camera": cam["id"], "editable": editable, "error": error, "detect": bool(cam.get("detect")), **value})
    response["Cache-Control"] = "no-store"
    return response
