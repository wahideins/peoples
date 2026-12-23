"""Pembacaan stream RTSP (OpenCV/FFmpeg) dan penyajian ke browser sebagai MJPEG.

Browser tidak bisa memutar RTSP langsung, jadi server membaca stream, menyandikan frame menjadi JPEG,
lalu mengirimnya sebagai multipart/x-mixed-replace yang bisa ditampilkan lewat <img>. Kotak deteksi
digambar di frame sebelum disandikan, sehingga selalu sinkron dengan gambar.

  config.py    pengaturan (transport, kualitas, batas fps, ...), dibaca dari settings.STREAM
  capture.py   membuka cv2.VideoCapture dengan opsi RTSP
  frames.py    encode JPEG dan gambar placeholder
  reader.py    thread pembaca satu kamera (+ reconnect otomatis)
  manager.py   mengelola banyak reader, menghentikan yang tak ditonton
  mjpeg.py     generator multipart untuk respons HTTP
"""
from .manager import get_manager

__all__ = ["get_manager"]
