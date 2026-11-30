"""Local video source for testing without an RTSP camera."""
import threading, time
from typing import Optional
import cv2
from .base import Frame, VideoSource

class FileSource(VideoSource):
    def __init__(self, path: str):
        if not path:
            raise ValueError("Set PS_VIDEO_FILE to a local video path.")
        self.path = path
        self._latest: Optional[Frame] = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="file-reader")
        self._thread.start()

    def _loop(self):
        cap = cv2.VideoCapture(self.path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        delay = 1.0 / max(fps, 1)
        while cap.isOpened() and not self._stop.is_set():
            ok, image = cap.read()
            if not ok:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            with self._lock:
                self._latest = Frame(image, time.perf_counter(), fps)
            self._stop.wait(delay)
        cap.release()

    def read_latest(self):
        with self._lock:
            frame = self._latest
            self._latest = None
            return frame

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
