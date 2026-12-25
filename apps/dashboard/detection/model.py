"""Pembungkus YOLO (Ultralytics) + pelacak ByteTrack. Dimuat malas agar Django tetap jalan tanpa ultralytics."""
import time

from .onnx_model import DetectorUnavailable, OnnxTracker  # noqa: F401  (DetectorUnavailable dipakai bersama)

INSTALL_HINT = "Paket 'ultralytics' belum terpasang. Jalankan: pip install -r requirements-detector.txt"


class YoloTracker:
    """detect(frame_bgr) -> (people, inference_ms); people = [{id, bbox:[x,y,w,h] norm, conf}] untuk kelas orang."""

    def __init__(self, cfg):
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise DetectorUnavailable(INSTALL_HINT) from exc
        self.cfg = cfg
        try:
            self.model = YOLO(cfg["model"])
        except Exception as exc:  # unduhan gagal / berkas rusak
            raise DetectorUnavailable(f"Gagal memuat model {cfg['model']!r}: {exc}") from exc

    def warmup(self, shape=(720, 1280, 3)):
        import numpy as np
        self.detect(np.zeros(shape, dtype=np.uint8))
        self.reset()

    def reset(self):
        """Lupakan state tracker (dipanggil saat stream tersambung ulang)."""
        predictor = getattr(self.model, "predictor", None)
        if predictor is not None and getattr(predictor, "trackers", None):
            for tr in predictor.trackers:
                if hasattr(tr, "reset"):
                    tr.reset()

    def detect(self, frame):
        cfg = self.cfg
        h, w = frame.shape[:2]
        kwargs = dict(persist=True, classes=[0], conf=cfg["conf"], imgsz=cfg["imgsz"],
                      tracker=cfg["tracker"], verbose=False)
        if cfg.get("device"):
            kwargs["device"] = cfg["device"]
        t0 = time.perf_counter()
        result = self.model.track(frame, **kwargs)[0]
        ms = (time.perf_counter() - t0) * 1000
        people = []
        boxes = result.boxes
        if boxes is None or boxes.id is None:  # belum ada track (mis. frame pertama / tak ada orang)
            return people, ms
        xyxy = boxes.xyxy.cpu().numpy()
        conf = boxes.conf.cpu().numpy()
        ids = boxes.id.cpu().numpy()
        for (x1, y1, x2, y2), c, i in zip(xyxy, conf, ids):
            x1, y1 = max(0.0, x1), max(0.0, y1)
            x2, y2 = min(float(w), x2), min(float(h), y2)
            if x2 <= x1 or y2 <= y1:
                continue
            people.append({"id": int(i), "conf": float(c),
                           "bbox": [x1 / w, y1 / h, (x2 - x1) / w, (y2 - y1) / h]})
        return people, ms


def load_detector(cfg):
    """Pilih backend dari ekstensi model: .onnx -> onnxruntime (ringan, CPU), selain itu Ultralytics (.pt)."""
    if str(cfg.get("model", "")).lower().endswith(".onnx"):
        return OnnxTracker(cfg)
    return YoloTracker(cfg)
