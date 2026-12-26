"""Mengelola pipeline deteksi untuk banyak kamera."""
import threading

from .model import load_detector
from .pipeline import DetectionPipeline


def _detect_fps(camera):
    from ..services import stream_options

    return stream_options.overrides(camera).get("detect_fps")


class DetectionManager:
    def __init__(self, config, *, detector_factory=load_detector, pipeline_factory=DetectionPipeline):
        self._config = config
        self._detector_factory = detector_factory
        self._pipeline_factory = pipeline_factory
        self._pipelines = {}
        self._lock = threading.RLock()

    def ensure(self, camera):
        """Pipeline untuk kamera ber-detect aktif, dibuat dan dimulai bila perlu. None bila deteksi tidak aktif."""
        if not camera.get("detect"):
            return None
        with self._lock:
            pipeline = self._pipelines.get(camera["id"])
            if pipeline is None:
                config = self._config
                fps = _detect_fps(camera)
                if fps:
                    config = {**config, "fps": fps}   # fps analisis khusus kamera ini
                pipeline = self._pipeline_factory(camera["id"], self._detector_factory, config)
                self._pipelines[camera["id"]] = pipeline
                pipeline.start()
            return pipeline

    def get(self, code):
        with self._lock:
            return self._pipelines.get(code)

    def remove(self, code):
        with self._lock:
            pipeline = self._pipelines.pop(code, None)
        if pipeline is not None:
            pipeline.stop()

    def reconfigure(self, config):
        """Pakai konfigurasi baru: hentikan semua pipeline (hitungan tersimpan ke disk dan dipulihkan saat dinyalakan lagi).
        Pemanggil menyalakan ulang kamera yang aktif (runtime.start_all)."""
        with self._lock:
            self._config = config
            codes = list(self._pipelines)
        for code in codes:
            self.remove(code)

    def shutdown(self):
        with self._lock:
            codes = list(self._pipelines)
        for code in codes:
            self.remove(code)


_manager = None
_lock = threading.Lock()


def get_detection_manager():
    global _manager
    with _lock:
        if _manager is None:
            from django.conf import settings

            from ..services import model_settings

            _manager = DetectionManager(model_settings.effective())
        return _manager
