"""Membuka stream dengan OpenCV (backend FFmpeg)."""
import os
import threading

_USER_OPTIONS = os.environ.get("OPENCV_FFMPEG_CAPTURE_OPTIONS")  # nilai dari pengguna (bila ada) saat modul dimuat
_open_lock = threading.Lock()  # OPENCV_FFMPEG_CAPTURE_OPTIONS berlaku untuk seluruh proses: atur dan buka di bawah kunci

class CaptureUnavailable(RuntimeError):
    """OpenCV tidak ada: mencoba ulang tidak akan membantu."""


def import_cv2():
    try:
        import cv2
    except ImportError:
        raise CaptureUnavailable(
            "OpenCV belum terpasang di server. Jalankan: pip install opencv-python"
        ) from None
    return cv2


def open_capture(url, config):
    """Buka stream. Kembalikan cv2.VideoCapture (periksa .isOpened())."""
    cv2 = import_cv2()
    # Dibaca OpenCV saat stream dibuka. allowed_media_types;video: abaikan audio kamera (tak dipakai, dan
    # AAC sering memicu "Error parsing AU header"). Pengguna boleh menimpa lewat variabel lingkungan OPENCV_FFMPEG_CAPTURE_OPTIONS (menggantikan transport per kamera).
    options = _USER_OPTIONS or f"rtsp_transport;{config.transport}|allowed_media_types;video"
    params = [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, int(config.open_timeout_ms),
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, int(config.read_timeout_ms),
    ]
    with _open_lock:
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = options
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
