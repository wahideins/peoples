"""Titik sambung sumber deteksi untuk satu kamera.

Hanya kamera ber-mode "demo" yang memakai simulasi. Untuk kamera sungguhan (hls/mjpeg),
fungsi di sini harus membaca hasil pipeline deteksi (mis. YOLO + ByteTrack) dan
mengembalikan JSON dengan bentuk yang sama seperti live_sim.snapshot(). Selama belum
terhubung, kami mengembalikan frame kosong yang jujur (bukan kotak palsu di atas video
asli), sehingga video tetap tampil dan UI memberi tahu bahwa deteksi belum tersedia.
"""
import time

from . import live_sim

NO_BACKEND_MESSAGE = "Backend deteksi belum terhubung. Video tampil tanpa kotak deteksi."


def get_config(camera):
    """Geometri tampilan (lantai, zona, garis hitung). Kamera nyata: kosong sampai dikalibrasi."""
    cfg = live_sim.config()
    if camera["mode"] != "demo":
        cfg.update(floor=None, zones=[], line=None)
    return cfg


def get_frame(camera, since=None):
    if camera["mode"] == "demo":
        return live_sim.snapshot(since=since)

    # TODO: hubungkan ke pipeline deteksi nyata (database/Redis/WebSocket relay) untuk camera["id"].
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
