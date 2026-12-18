"""Single-process camera inference worker for the Django MJPEG dashboard."""
import logging
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

import cv2

# Load project settings before importing config.py (its defaults are read at import time).
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
except ImportError:
    pass

from .config import Config, TRACKER_CONFIG, TRACK_BUFFER, TRAIL_LENGTH
from .detection.factory import create_detector
from .sources.file_source import FileSource
from .sources.rtsp_source import RTSPSource
from .tracking.bytetrack import ByteTrack
from .utils.metrics import RollingFPS

log = logging.getLogger("peoplesense.web_stream")


class DashboardCamera:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()
        self._jpeg = None
        self._last_frame_at = 0.0
        self._error = ""
        self._stats = {"fps": 0.0, "camera_fps": 0.0, "latency_ms": 0.0,
                       "people": 0, "detections": 0, "status": "starting"}

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="peoplesense-dashboard-camera", daemon=True)
        self._thread.start()

    def _run(self):
        source = tracker = None
        try:
            cfg = Config()
            if cfg.source.lower() == "file":
                source = FileSource(cfg.file_path)
            elif cfg.source.lower() == "rtsp":
                source = RTSPSource(cfg.rtsp_url, cfg.reconnect_delay, cfg.max_reconnect_delay)
            else:
                raise ValueError("PS_SOURCE harus 'rtsp' atau 'file'.")

            detector = create_detector(cfg)
            tracker = ByteTrack(detector, TRACKER_CONFIG)
            source.start()
            meter = RollingFPS()
            trails = defaultdict(lambda: deque(maxlen=max(1, TRAIL_LENGTH)))
            seen, last_seen, frame_index = set(), {}, 0
            log.info("Dashboard camera worker started")

            while not self._stop.is_set():
                packet = source.read_latest()
                if packet is None:
                    with self._lock:
                        if time.time() - self._last_frame_at > 5:
                            self._stats["status"] = "reconnecting" if self._last_frame_at else "connecting"
                    self._stop.wait(.02)
                    continue

                frame_index += 1
                frame = packet.image.copy()
                started = time.perf_counter()
                tracks = tracker.update(frame)
                latency = (time.perf_counter() - started) * 1000
                meter.tick()
                ids = {t.track_id for t in tracks}
                seen.update(ids)
                for tid in ids:
                    last_seen[tid] = frame_index
                lost = sum(1 for tid, last in last_seen.items()
                           if frame_index - last <= TRACK_BUFFER and tid not in ids)

                for t in tracks:
                    x1, y1, x2, y2 = t.xyxy
                    color = (50, 230, 80)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    cv2.putText(frame, f"ID {t.track_id} | {t.confidence:.2f}",
                                (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, .55, color, 2)
                    center = ((x1 + x2) // 2, (y1 + y2) // 2)
                    trails[t.track_id].append(center)
                    points = list(trails[t.track_id])
                    for a, b in zip(points, points[1:]):
                        cv2.line(frame, a, b, color, 2)

                lines = ["PeopleSense | Live Camera", f"People tracked: {len(tracks)}",
                         f"Tracking FPS: {meter.fps:.1f} | Camera FPS: {packet.source_fps:.1f}",
                         f"Latency: {latency:.1f} ms | Detections: {tracker.last_detection_count}",
                         f"Recently lost (estimate): {lost} | IDs this session: {len(seen)}"]
                for i, line in enumerate(lines):
                    y = 25 + i * 24
                    cv2.putText(frame, line, (14, y), cv2.FONT_HERSHEY_SIMPLEX, .58, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(frame, line, (14, y), cv2.FONT_HERSHEY_SIMPLEX, .58, (255, 255, 255), 1, cv2.LINE_AA)

                ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
                if ok:
                    with self._lock:
                        self._jpeg = encoded.tobytes()
                        self._last_frame_at = time.time()
                        self._error = ""
                        self._stats = {"fps": round(meter.fps, 1),
                                       "camera_fps": round(packet.source_fps, 1),
                                       "latency_ms": round(latency, 1), "people": len(tracks),
                                       "detections": tracker.last_detection_count,
                                       "status": "connected", "recently_lost": lost,
                                       "session_ids": len(seen)}
                if cfg.stream_fps_limit > 0:
                    self._stop.wait(max(0, 1 / cfg.stream_fps_limit - latency / 1000))
        except Exception as exc:
            log.exception("Dashboard camera worker failed")
            with self._lock:
                self._error = str(exc)
                self._stats["status"] = "error"
        finally:
            if source:
                source.stop()
            if tracker:
                tracker.reset()

    def snapshot(self):
        with self._lock:
            stats = dict(self._stats)
            if self._error:
                stats["message"] = self._error
            return stats

    def frames(self):
        self.start()
        last = None
        while True:
            with self._lock:
                frame = self._jpeg
            if frame is not None and frame is not last:
                last = frame
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                       + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n")
            time.sleep(.04)


camera = DashboardCamera()
