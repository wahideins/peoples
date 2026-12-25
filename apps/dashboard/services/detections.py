"""Titik sambung sumber deteksi untuk satu kamera.

Hanya kamera ber-mode "demo" yang memakai simulasi. Untuk kamera sungguhan (hls/mjpeg),
fungsi di sini harus membaca hasil pipeline deteksi (mis. YOLO + ByteTrack) dan
mengembalikan JSON dengan bentuk yang sama seperti live_sim.snapshot(). Selama belum
terhubung, kami mengembalikan frame kosong yang jujur (bukan kotak palsu di atas video
asli), sehingga video tetap tampil dan UI memberi tahu bahwa deteksi belum tersedia.
"""
import time

from django.conf import settings

from . import model_settings

from ..detection.calibration import CalibrationStore
from ..detection.manager import get_detection_manager
from . import live_sim

NO_BACKEND_MESSAGE = ("Deteksi nonaktif untuk kamera ini. Set PS_DETECT=true di .env (hanya untuk mode rtsp) "
                      "lalu jalankan ulang server. Video tampil tanpa kotak deteksi.")


def get_config(camera):
    """Geometri tampilan (lantai, zona, garis hitung). Kamera nyata: kosong sampai dikalibrasi."""
    cfg = live_sim.config()
    if camera["mode"] != "demo":
        cfg.update(floor=None, zones=[], line=None, calibratable=False)
    if camera.get("detect"):
        store = CalibrationStore(settings.DETECTOR["calibration_dir"], camera["id"], recheck=0)
        calib = store.get()
        fps = model_settings.effective()["fps"]
        cfg.update(
            zones=calib["zones"], line=calib["line"], calibratable=True,
            calibration_error=store.error,
            # waktu tampil harus mundur cukup jauh agar ada >= 2 frame untuk diinterpolasi
            base_delay=round(max(0.6, 2.0 / fps + 0.3), 2),
        )
    return cfg


def get_frame(camera, since=None):
    if camera["mode"] == "demo":
        return live_sim.snapshot(since=since)

    if camera.get("detect"):
        pipeline = get_detection_manager().ensure(camera)  # sudah berjalan bila autostart/stream aktif
        return pipeline.frame(since)
    return {
        "ts": round(time.time(), 3),
        "source": "none",
        "simulated": False,
        "fps": None,
        "inference_ms": None,
        "detections": [],
        "events": [],
        "message": NO_BACKEND_MESSAGE,
    }
