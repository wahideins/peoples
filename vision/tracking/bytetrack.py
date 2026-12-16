"""ByteTrack adapter with a lower detector threshold for weak-match recovery."""
from .base import Track, Tracker
from ..config import TRACK_CONFIDENCE

class ByteTrack(Tracker):
    def __init__(self, detector, tracker_config="vision/tracking/bytetrack_peoplesense.yaml"):
        if not hasattr(detector, "model"):
            raise TypeError("Expected detector with Ultralytics model attribute")
        self.detector = detector
        self.tracker_config = tracker_config
        self.last_detection_count = 0

    def update(self, frame):
        d = self.detector
        result = d.model.track(
            source=frame, persist=True, tracker=self.tracker_config,
            conf=TRACK_CONFIDENCE, imgsz=d.image_size,
            classes=[d.person_class_id], device=d.device, verbose=False
        )[0]
        boxes = getattr(result, "boxes", None)
        self.last_detection_count = len(boxes) if boxes is not None else 0
        if boxes is None or boxes.id is None:
            return []
        ids = boxes.id.int().cpu().tolist()
        xyxy = boxes.xyxy.int().cpu().tolist()
        confs = boxes.conf.cpu().tolist()
        classes = boxes.cls.int().cpu().tolist()
        return [Track(int(tid), tuple(int(v) for v in box), float(conf), int(cls))
                for tid, box, conf, cls in zip(ids, xyxy, confs, classes)]

    def reset(self):
        try:
            predictor = self.detector.model.predictor
            if predictor is not None:
                predictor.trackers = []
                predictor.vid_path = [None]
        except Exception:
            pass
