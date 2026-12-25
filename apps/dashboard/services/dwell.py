"""Data dwell time per zona untuk kartu analisis: nyata (dari pipeline deteksi) bila ada, jika tidak data contoh."""
from django.conf import settings

from . import cameras
from ..detection.manager import get_detection_manager
from . import mock_data


def detect_cameras():
    return [c for c in cameras.all_cameras() if c.get("detect")]


def payload(code=None):
    cams = detect_cameras()
    cam = next((c for c in cams if c["id"] == code), None) if code else (cams[0] if cams else None)
    if cam is not None:
        stats = get_detection_manager().ensure(cam).zone_stats()
        if stats:
            return {
                "source": "model", "camera": cam["id"], "camera_name": cam.get("name", cam["id"]), "unit": "detik",
                "zones": [{
                    "id": z["id"], "name": z["name"], "visitors": z["visits"], "inside": z["inside"],
                    "avg": z["avg_s"], "median": z["median_s"], "p90": z["p90_s"], "max": z["max_s"],
                    "min_dwell_s": z["min_dwell_s"],
                } for z in stats],
            }
    return {**mock_data.dwell(), "source": "mock", "unit": "menit"}
