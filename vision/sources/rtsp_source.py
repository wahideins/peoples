"""Latest-frame RTSP reader. Old frames are replaced to avoid accumulating lag."""
import logging
import threading
import time
from typing import Optional
import cv2
from .base import Frame, VideoSource

log = logging.getLogger("peoplesense.source")

class RTSPSource(VideoSource):
    def __init__(self, url: str, reconnect_delay: float = 2, max_reconnect_delay: float = 15):
        if not url:
            raise ValueError("RTSP URL is empty. Set PS_RTSP_URL in your environment.")
        self.url = url
        self.reconnect_delay = reconnect_delay
        self.max_reconnect_delay = max_reconnect_delay
        self._latest: Optional[Frame] = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._capture = None
        self._fps_count = 0
        self._fps_start = time.monotonic()
        self.source_fps = 0.0

    def _open(self):
        # Timeout properties are backend-dependent; OpenCV/FFmpeg supports these on many builds.
        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000)
        if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000)
        if not cap.isOpened():
            cap.release()
            return None
        return cap

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="rtsp-reader", daemon=True)
        self._thread.start()

    def _loop(self):
        backoff = self.reconnect_delay
        while not self._stop.is_set():
            cap = self._open()
            self._capture = cap
            if cap is None:
                log.warning("RTSP open failed; retrying in %.1fs", backoff)
                self._stop.wait(backoff)
                backoff = min(backoff * 1.5, self.max_reconnect_delay)
                continue
            log.info("RTSP stream connected")
            backoff = self.reconnect_delay
            while not self._stop.is_set():
                ok, image = cap.read()
                if not ok or image is None:
                    log.warning("RTSP read failed; reconnecting")
                    break
                now = time.time()
                with self._lock:
                    self._latest = Frame(image=image, captured_at=now, source_fps=self.source_fps)
                self._fps_count += 1
                elapsed = time.monotonic() - self._fps_start
                if elapsed >= 1:
                    self.source_fps = self._fps_count / elapsed
                    self._fps_count = 0
                    self._fps_start = time.monotonic()
            cap.release()
            self._capture = None
            if not self._stop.is_set():
                self._stop.wait(backoff)
                backoff = min(backoff * 1.5, self.max_reconnect_delay)

    def read_latest(self):
        with self._lock:
            frame = self._latest
            self._latest = None
            return frame

    def stop(self):
        self._stop.set()
        cap = self._capture
        if cap is not None:
            cap.release()
        if self._thread:
            self._thread.join(timeout=3)
