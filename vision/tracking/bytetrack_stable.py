"""Stable ByteTrack adapter for PeopleSense Milestone 2.1.

Keep one YOLO model instance and one tracker adapter for the lifetime of the stream.
This adapter intentionally counts track IDs as diagnostics only, not visitor counts.
"""
from dataclasses import dataclass
from pathlib import Path
import os
import shutil
import time

@dataclass
class TrackObservation:
    track_id: int
    xyxy: tuple[int, int, int, int]
    confidence: float
    cls_id: int

class TrackerDiagnostics:
    def __init__(self):
        self.total_ids_generated = set()
        self.last_active_ids = set()
        self.new_ids_last_frame = 0
        self.lost_ids_last_frame = 0
        self.frames = 0
        self.last_update_ms = 0.0

    def update(self, tracks):
        ids = {t.track_id for t in tracks}
        new_ids = ids - self.total_ids_generated
        lost = self.last_active_ids - ids
        self.total_ids_generated.update(ids)
        self.new_ids_last_frame = len(new_ids)
        self.lost_ids_last_frame = len(lost)
        self.last_active_ids = ids
        self.frames += 1
        return {
            "active_tracks": len(ids),
            "new_ids_this_frame": len(new_ids),
            "tracks_missing_since_previous_frame": len(lost),
            "ids_generated_session": len(self.total_ids_generated),
            "frames_processed": self.frames,
        }

class StableByteTrack:
    """Adapter around Ultralytics model.track(). Reuse the same instance per camera."""
    def __init__(self, model, conf=0.35, imgsz=640, device=None, tracker_yaml=None):
        self.model = model
        self.conf = float(conf)
        self.imgsz = int(imgsz)
        self.device = device
        default_yaml = Path(__file__).resolve().parents[2] / "config" / "bytetrack_people.yaml"
        if tracker_yaml is None:
            write_tracker_yaml_from_env(default_yaml)
        self.tracker_yaml = str(tracker_yaml or default_yaml)
        self.diagnostics = TrackerDiagnostics()
        self._last_results = None

    def update(self, frame):
        start = time.perf_counter()
        kwargs = dict(
            persist=True, tracker=self.tracker_yaml, conf=self.conf,
            imgsz=self.imgsz, verbose=False
        )
        if self.device not in (None, "", "auto"):
            kwargs["device"] = self.device
        results = self.model.track(frame, **kwargs)
        self._last_results = results
        tracks = []
        if results and results[0].boxes is not None:
            boxes = results[0].boxes
            if boxes.id is not None:
                xyxy = boxes.xyxy.cpu().tolist()
                ids = boxes.id.int().cpu().tolist()
                confs = boxes.conf.cpu().tolist()
                clss = boxes.cls.int().cpu().tolist()
                for box, tid, score, cls_id in zip(xyxy, ids, confs, clss):
                    # person class only (COCO class 0)
                    if cls_id != 0:
                        continue
                    tracks.append(TrackObservation(
                        int(tid), tuple(int(round(v)) for v in box),
                        float(score), int(cls_id)
                    ))
        stats = self.diagnostics.update(tracks)
        self.diagnostics.last_update_ms = (time.perf_counter() - start) * 1000
        return tracks, stats

    def reset(self):
        """Reset diagnostics. Tracker state reset requires a fresh model instance."""
        self.diagnostics = TrackerDiagnostics()
        self._last_results = None
