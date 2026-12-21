"""Klien HTTP ke worker deteksi (python manage.py run_detector)."""
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

OFFLINE_MESSAGE = "Worker deteksi belum berjalan. Jalankan di terminal lain: python manage.py run_detector"
TIMEOUT = 2.0
# Jangan lewat proxy sistem/HTTP_PROXY: ini panggilan lokal ke worker (proxy Windows sering membuat 127.0.0.1 gagal).
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _base():
    d = settings.DETECTOR
    return f"http://{d['host']}:{d['port']}"


def fetch_frame(camera_id, since=None):
    """Hasil deteksi terbaru dari worker, atau frame kosong berisi pesan bila worker tidak terjangkau."""
    params = {"camera": camera_id}
    if since is not None:
        params["since"] = since
    url = f"{_base()}/frame?{urllib.parse.urlencode(params)}"
    try:
        with _OPENER.open(url, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        logging.getLogger(__name__).warning("Worker deteksi tidak terjangkau di %s: %s", url, exc)
        return {
            "ts": round(time.time(), 3), "source": "none", "simulated": False, "fps": None,
            "inference_ms": None, "detections": [], "events": [], "message": OFFLINE_MESSAGE,
        }