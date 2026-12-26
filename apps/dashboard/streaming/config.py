"""Pengaturan streaming (nilai dari settings.STREAM, yang dibaca dari .env)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class StreamConfig:
    transport: str = "tcp"  # tcp lebih andal daripada udp pada jaringan yang kehilangan paket
    max_width: int = 1280  # frame lebih lebar diperkecil sebelum dikirim ke browser (0 = ukuran asli)
    min_width: int = 0  # sumber lebih sempit dari ini diberi peringatan (tidak dibesarkan); 0 = tanpa peringatan
    jpeg_quality: int = 80
    max_fps: float = 15.0  # batas kirim ke browser (pembacaan tetap penuh)
    open_timeout_ms: int = 8000
    read_timeout_ms: int = 8000
    retry_min: float = 2.0  # jeda awal sebelum mencoba sambung ulang (detik)
    retry_max: float = 30.0
    idle_stop_seconds: float = 20.0  # hentikan pembaca bila tak ada penonton selama ini
    placeholder_interval: float = 2.0  # kirim gambar "menghubungkan" tiap sekian detik


def load_config():
    from django.conf import settings

    return StreamConfig(**settings.STREAM)
