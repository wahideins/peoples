"""Worker per kamera: capture -> model -> analytics. Pabrik capture/detektor bisa disuntik untuk pengujian."""
import threading
import time

from .analytics import CameraAnalytics
from .calibration import CalibrationStore


class CameraWorker(threading.Thread):
    def __init__(self, cam, cfg, capture_factory, detector, log=print):
        super().__init__(name=f"detect-{cam['id']}", daemon=True)
        self.cam, self.cfg, self.log = cam, cfg, log
        self.capture = capture_factory(cam["detect_source"])
        self.detector = detector
        self.analytics = CameraAnalytics()
        self.calib = CalibrationStore(cfg["calibration_dir"], cam["id"])
        self.stop_event = threading.Event()
        self._frames = []   # waktu pemrosesan, untuk menghitung FPS nyata

    def run(self):
        self.capture.start()
        interval = 1.0 / self.cfg["fps"]
        seq, gen, next_at = 0, None, 0.0
        while not self.stop_event.is_set():
            wait = next_at - time.time()
            if wait > 0 and self.stop_event.wait(wait):
                break
            item = self.capture.read(seq)
            if item is None:
                if not self.capture.connected:
                    self.analytics.update(time.time(), [], self.calib.get(), message=self.capture.error or "Menyambung ke kamera…")
                self.stop_event.wait(0.05)
                continue
            frame, t, seq = item
            if gen != getattr(self.capture, "generation", 0):
                gen = getattr(self.capture, "generation", 0)
                if hasattr(self.detector, "reset"):
                    self.detector.reset()
            next_at = time.time() + interval
            try:
                people, ms = self.detector.detect(frame)
            except Exception as exc:
                self.log(f"[{self.cam['id']}] error inferensi: {exc}")
                self.analytics.update(t, [], self.calib.get(), message=f"Error inferensi: {exc}")
                self.stop_event.wait(1.0)
                continue
            now = time.time()
            self._frames = [x for x in self._frames if now - x < 5] + [now]
            fps = round(len(self._frames) / 5, 1) if len(self._frames) < 2 else round((len(self._frames) - 1) / (now - self._frames[0]), 1)
            calib = self.calib.get()
            msg = f"Kalibrasi tidak valid ({self.calib.error}); memakai yang lama." if self.calib.error else None
            self.analytics.update(t, people, calib, fps=fps, inference_ms=round(ms, 1), message=msg)

    def stop(self):
        self.stop_event.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=5)   # hentikan pembaca dulu, baru tutup capture
        self.capture.stop()

    def frame(self, since=None):
        snap = self.analytics.snapshot(time.time(), since)
        snap["calibration"] = self.calib.get()
        return snap