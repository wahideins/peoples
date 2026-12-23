"""Menyambungkan stream video dengan deteksi untuk kamera RTSP.

Satu tempat yang tahu cara menyalakan sebuah kamera: dipakai view stream, API live, dan autostart.
"""
import logging

from django.conf import settings

<<<<<<< HEAD
from . import cameras
from .detector.manager import get_detection_manager
from .streaming import get_manager
=======
from detection.manager import get_detection_manager
from camera import get_manager
>>>>>>> fc4503bdb38f90310525c4b4e6376e4b5ba8b00d

LOG = logging.getLogger(__name__)


def ensure_camera(camera):
    """Pastikan pembaca stream (dan deteksi bila aktif) berjalan. Kembalikan RtspReader."""
    pipeline = get_detection_manager().ensure(camera)
    keep_alive = pipeline is not None and pipeline.active
    return get_manager().ensure(
        camera["id"],
        camera["rtsp_url"],
        on_frame=pipeline.submit if pipeline else None,
        annotate=pipeline.annotate if pipeline else None,
        keep_alive=keep_alive,
    )


def stream_info(camera, reader):
    """Status stream untuk browser, dengan kunci yang dipakai UI: state (starting|running|error|stopped), error."""
    st = reader.status()
    state = {"live": "running", "connecting": "starting", "idle": "starting", "stopped": "stopped"}.get(st.state, "error")
    info = {"state": state, "error": st.message if state == "error" else None}
    if st.width:
        info.update(width=st.width, height=st.height, fps=st.fps)
    return info


def start_all():
    """Nyalakan kamera RTSP ber-detect aktif sejak server hidup (agar penghitungan tak bergantung penonton)."""
    started = []
    for camera in cameras.all_cameras():
        if camera["mode"] == "rtsp" and camera.get("detect"):
            try:
                ensure_camera(camera)
                started.append(camera["id"])
            except Exception:  # noqa: BLE001
                LOG.exception("Gagal menyalakan kamera %s", camera["id"])
    return started
