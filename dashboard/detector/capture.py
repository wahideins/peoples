"""Pembacaan video via OpenCV dengan reconnect otomatis. Hanya frame TERBARU yang diproses (tanpa antrean)."""
import os
import threading
import time


def mask(text, source):
    """Sembunyikan kata sandi dari pesan error."""
    try:
        from urllib.parse import urlsplit
        pw = urlsplit(source).password
    except ValueError:
        pw = None
    return text.replace(pw, "***") if pw else text


class Capture:
    """Thread yang terus grab() frame; read() mengambil frame terbaru (retrieve hanya bila diminta)."""

    def __init__(self, source, open_timeout_ms=8000, read_timeout_ms=8000, backoff=(1, 2, 5, 10), is_file=None):
        self.source = source
        self.open_timeout_ms, self.read_timeout_ms = open_timeout_ms, read_timeout_ms
        self.backoff = backoff
        self.is_file = (not str(source).lower().startswith(("rtsp", "http", "rtmp"))) if is_file is None else is_file
        self.error = None
        self.connected = False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._seq = 0
        self._t = 0.0
        self._cap = None
        self._thread = None
        self.generation = 0  # naik tiap kali tersambung ulang

    def start(self):
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        self._thread = threading.Thread(target=self._loop, name="capture", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _open(self):
        import cv2
        params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms, cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms]
        cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG, params)
        if not cap.isOpened():
            cap.release()
            return None
        return cap

    def _loop(self):
        attempt = 0
        while not self._stop.is_set():
            try:
                cap = self._open()
            except Exception as exc:
                cap, self.error = None, mask(f"OpenCV error: {exc}", self.source)
            if cap is None:
                self.connected = False
                self.error = self.error or "Gagal membuka video (cek URL, kata sandi, channel, atau batas koneksi kamera)."
                self._stop.wait(self.backoff[min(attempt, len(self.backoff) - 1)])
                attempt += 1
                continue
            attempt = 0
            self.connected, self.error = True, None
            self.generation += 1
            self._cap = cap
            fails = 0
            while not self._stop.is_set():
                with self._lock:  # grab & retrieve tak boleh bersamaan pada satu capture
                    ok = cap.grab()
                    if ok:
                        self._seq += 1
                        self._t = time.time()
                if not ok:
                    if self.is_file:      # berkas video habis -> ulang dari awal (berguna untuk uji)
                        cap.set(1, 0)     # CAP_PROP_POS_FRAMES
                        fails += 1
                        if fails > 3:
                            break
                        continue
                    self.error = "Stream terputus, menyambung ulang…"
                    break
                fails = 0
                if self.is_file:
                    time.sleep(0.04)
            self.connected = False
            with self._lock:  # lepas di bawah kunci agar read() tidak memakai capture yang sudah ditutup
                self._cap = None
                cap.release()
            if not self._stop.is_set():
                self._stop.wait(self.backoff[0])

    def read(self, last_seq=0):
        """(frame, t, seq) untuk frame terbaru yang BELUM pernah diambil; None bila belum ada yang baru."""
        with self._lock:
            cap, seq, t = self._cap, self._seq, self._t
            if cap is None or seq == last_seq or seq == 0:
                return None
            try:
                ok, frame = cap.retrieve()
            except Exception:  # cv2.error saat stream baru putus/ditutup
                return None
        return (frame, t, seq) if ok and frame is not None else None