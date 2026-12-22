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

                # Compact translucent diagnostics panel keeps the camera image readable.
                lines = [
                    "PEOPLESENSE  |  LIVE CAMERA",
                    f"Orang terpantau: {len(tracks)}   |   Deteksi: {tracker.last_detection_count}",
                    f"FPS proses: {meter.fps:.1f}   |   FPS kamera: {packet.source_fps:.1f}",
                    f"Latensi: {latency:.1f} ms   |   Hilang sementara: {lost}",
                ]
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = 0.52
                thickness = 1
                line_gap = 25
                padding = 13
                text_sizes = [cv2.getTextSize(line, font, font_scale, thickness)[0] for line in lines]
                panel_width = min(frame.shape[1] - 20, max(size[0] for size in text_sizes) + padding * 2)
                panel_height = line_gap * len(lines) + padding
                panel_x, panel_y = 12, 12
                overlay = frame.copy()
                cv2.rectangle(overlay, (panel_x, panel_y),
                              (panel_x + panel_width, panel_y + panel_height), (12, 20, 32), -1)
                cv2.addWeighted(overlay, 0.76, frame, 0.24, 0, frame)
                for i, line in enumerate(lines):
                    y = panel_y + padding + 15 + i * line_gap
                    color = (120, 235, 150) if i == 0 else (245, 248, 252)
                    cv2.putText(frame, line, (panel_x + padding, y), font, font_scale,
                                color, thickness, cv2.LINE_AA)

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
