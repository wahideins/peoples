"""Relay RTSP -> HLS memakai ffmpeg untuk kamera bermode "rtsp".

Browser tidak bisa memutar RTSP, jadi untuk tiap kamera rtsp server menjalankan satu proses
ffmpeg yang menulis HLS ke <HLS_ROOT>/<id>/index.m3u8 (disajikan di /hls/<id>/index.m3u8).

- Mulai malas: ffmpeg baru dijalankan saat ada yang membuka dashboard (ensure()).
- Berhenti otomatis bila tidak ada yang menonton selama settings.RTSP_IDLE_SECONDS.
- Dijalankan ulang bila mati atau macet (playlist berhenti diperbarui), dengan jeda antar percobaan.
- URL RTSP (berikut kredensial) tidak pernah dikirim ke browser dan disamarkan dari pesan galat.
- ffmpeg dijalankan tanpa shell (argumen berupa list), jadi nilai dari .env tidak bisa menyisipkan perintah.

Asumsi: satu instance server per folder HLS. Jika server sebelumnya mati mendadak dan meninggalkan
ffmpeg yatim, ffmpeg itu dicari lewat ffmpeg.pid dan dihentikan sebelum yang baru dijalankan.
"""
import atexit
import logging
import os
import re
import signal
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

from django.conf import settings

log = logging.getLogger(__name__)

START_TIMEOUT = 20.0      # detik menunggu playlist pertama sebelum dianggap gagal
STALL_TIMEOUT = 20.0      # playlist tidak diperbarui selama ini -> dianggap macet
RESTART_BACKOFF = 3.0     # jeda minimum antar percobaan menjalankan ffmpeg
WATCHDOG_EVERY = 5.0
STOP_GRACE = 2.0          # detik menunggu ffmpeg berhenti baik-baik sebelum dipaksa

_lock = threading.RLock()
_relays = {}
_watchdog_started = False

_CREDENTIALS = re.compile(r"(rtsps?://)[^/@\s]+@", re.I)


# --------------------------------------------------------------------------- util
def hls_dir(cam_id):
    return Path(settings.HLS_ROOT) / cam_id


def playlist_path(cam_id):
    return hls_dir(cam_id) / "index.m3u8"


def mask(text, url=""):
    """Samarkan URL RTSP dan kredensial di dalam teks."""
    if url:
        text = text.replace(url, "rtsp://***")
    return _CREDENTIALS.sub(r"\1***@", text)


def build_command(cam):
    """Perintah ffmpeg untuk satu kamera (list argumen, tanpa shell)."""
    codec = cam.get("codec") or settings.RTSP_CODEC
    transport = cam.get("transport") or settings.RTSP_TRANSPORT
    if codec not in ("copy", "libx264") or transport not in ("tcp", "udp"):
        raise ValueError(f"codec/transport kamera {cam['id']!r} tidak valid")
    out = hls_dir(cam["id"])
    if codec == "copy":
        video = ["-c:v", "copy"]
    else:
        video = ["-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
                 "-pix_fmt", "yuv420p", "-g", "25", "-sc_threshold", "0"]
    return [
        settings.FFMPEG_PATH, "-hide_banner", "-loglevel", "warning",
        "-rtsp_transport", transport, "-fflags", "+genpts", "-i", cam["rtsp_url"],
        "-an", *video,
        "-f", "hls", "-hls_time", "1", "-hls_list_size", "6",
        "-hls_flags", "delete_segments+program_date_time",
        # Nomor segmen unik per proses agar cache browser tidak menyajikan segmen lama setelah restart.
        "-start_number", str(int(time.time()) % 1_000_000_000),
        "-hls_segment_filename", str(out / "seg_%d.ts"),
        str(out / "index.m3u8"),
    ]


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return None


# --------------------------------------------------------------------------- proses lama
def _pid_is_ffmpeg(pid):
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=10).stdout
            return "ffmpeg" in out.lower()
        comm = Path(f"/proc/{pid}/comm")
        if comm.exists():
            return "ffmpeg" in comm.read_text().lower()
        out = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True, timeout=10).stdout
        return "ffmpeg" in out.lower()
    except Exception:  # noqa: BLE001 - gagal memeriksa = anggap bukan ffmpeg
        return False


def _kill_pid(pid):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
        else:
            os.kill(pid, signal.SIGKILL)
    except Exception:  # noqa: BLE001
        pass


def _kill_stale(out):
    """Hentikan ffmpeg yatim dari server sebelumnya (dicatat di ffmpeg.pid)."""
    pidfile = out / "ffmpeg.pid"
    try:
        pid = int(pidfile.read_text().strip())
    except (OSError, ValueError):
        return
    if pid != os.getpid() and _pid_is_ffmpeg(pid):
        log.warning("Menghentikan ffmpeg lama (PID %s) di %s", pid, out)
        _kill_pid(pid)
        time.sleep(0.5)
    pidfile.unlink(missing_ok=True)


# --------------------------------------------------------------------------- relay
class _Relay:
    def __init__(self, cam):
        self.cam = cam
        self.proc = None
        self.started_at = 0.0
        self.last_attempt = 0.0
        self.last_touch = time.time()
        self.error = None
        self.stderr = deque(maxlen=12)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None


def _tail(r):
    lines = list(r.stderr)[-3:]
    return " | ".join(lines)[:300]


# Pola galat ffmpeg yang umum -> petunjuk yang mudah dipahami.
_HINTS = [
    (r"401 Unauthorized|Unauthorized", "Autentikasi ditolak. Periksa username dan password di URL RTSP."),
    (r"403 Forbidden|Forbidden", "Akses ke stream ditolak kamera. Periksa hak akses akun kamera."),
    (r"404 Not Found", "Path stream tidak ditemukan. Periksa bagian akhir URL RTSP."),
    (r"Connection refused", "Kamera menolak koneksi. Periksa IP dan port RTSP (biasanya 554)."),
    (r"timed out|Connection timed out", "Koneksi ke kamera timeout. Periksa IP kamera dan jaringan."),
    (r"No route to host|Network is unreachable", "Kamera tidak terjangkau dari server. Periksa jaringan."),
    (r"Name or service not known|Could not resolve|nodename nor servname|getaddrinfo", "Nama host kamera tidak dapat ditemukan."),
    (r"-10054|Connection reset|Failed reading RTSP data", (
        "Kamera memutus koneksi tepat setelah terhubung. Penyebab umum: (1) batas koneksi RTSP kamera/NVR penuh, tutup "
        "VLC/aplikasi lain dan ffmpeg sisa; (2) path atau nomor channel salah (NVR Hikvision: 1501 = channel 15, kamera "
        "tunggal: 101 utama / 102 sub); (3) pembatasan alamat IP atau pengaturan autentikasi RTSP di kamera; "
        "(4) akun tidak punya izin live view.")),
    (r"Invalid data found", (
        "Alamat itu terhubung, tetapi jawabannya bukan stream RTSP yang valid. Periksa: (1) port, RTSP biasanya 554 "
        "(80/8080 umumnya web/HTTP); (2) path stream di akhir URL sesuai merek kamera; (3) karakter khusus di kata sandi "
        "sudah di-URL-encode (@ jadi %40, # jadi %23); (4) coba PS_RTSP_TRANSPORT=udp.")),
]


def _describe(r, fallback):
    """Pesan galat untuk pengguna: petunjuk ramah (jika dikenali) + detail ffmpeg yang sudah disamarkan."""
    tail = _tail(r)
    for pattern, hint in _HINTS:
        if re.search(pattern, tail, re.I):
            return f"{hint} Detail: {tail}"
    return tail or fallback


def _drain(r, proc):
    for raw in iter(proc.stderr.readline, b""):
        line = mask(raw.decode("utf-8", "replace").strip(), r.cam.get("rtsp_url", ""))
        line = re.sub(r"^\[[^\]]*@ 0x[0-9a-f]+\]\s*", "", line)  # buang awalan internal seperti [in#0 @ 0x55...]
        if line:
            r.stderr.append(line)


def _spawn(r, now):
    cam = r.cam
    r.last_attempt = now
    out = hls_dir(cam["id"])
    try:
        out.mkdir(parents=True, exist_ok=True)
        _kill_stale(out)
        for old in [*out.glob("*.ts"), out / "index.m3u8"]:
            old.unlink(missing_ok=True)
        r.stderr.clear()
        r.proc = subprocess.Popen(build_command(cam), stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except FileNotFoundError:
        r.proc = None
        r.error = f"ffmpeg tidak ditemukan ({settings.FFMPEG_PATH}). Pasang ffmpeg atau isi PS_FFMPEG_PATH di .env."
        return
    except (OSError, ValueError) as exc:
        r.proc = None
        r.error = mask(f"Gagal menjalankan ffmpeg: {exc}", cam.get("rtsp_url", ""))
        return
    r.started_at = now  # r.error sengaja dipertahankan sampai stream benar-benar berjalan
    try:
        (out / "ffmpeg.pid").write_text(str(r.proc.pid))
    except OSError:
        pass
    threading.Thread(target=_drain, args=(r, r.proc), daemon=True).start()
    _ensure_watchdog()
    log.info("Relay RTSP %s dimulai (PID %s)", cam["id"], r.proc.pid)


def _stop(r):
    proc, r.proc = r.proc, None
    if proc is not None:
        if proc.poll() is None:
            try:
                proc.stdin.write(b"q")  # perintah berhenti baik-baik milik ffmpeg
                proc.stdin.flush()
            except Exception:  # noqa: BLE001
                pass
            try:
                proc.wait(timeout=STOP_GRACE)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=STOP_GRACE)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        try:
            proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass
    out = hls_dir(r.cam["id"])
    (out / "ffmpeg.pid").unlink(missing_ok=True)
    (out / "index.m3u8").unlink(missing_ok=True)  # supaya klien tidak memutar playlist basi


def _reap(r):
    """Catat penyebab bila ffmpeg sudah berhenti sendiri."""
    if r.proc is not None and r.proc.poll() is not None:
        time.sleep(0.05)  # beri waktu thread pembaca stderr menyelesaikan baris terakhir
        r.error = _describe(r, f"ffmpeg berhenti (kode {r.proc.returncode}).")
        r.proc = None


def _snapshot(r, now):
    if r.alive():
        mtime = _mtime(playlist_path(r.cam["id"]))
        if mtime is None:
            if now - r.started_at > START_TIMEOUT:
                return {"state": "error", "error": _describe(r, (
                    f"Tidak ada keluaran dari kamera setelah {int(START_TIMEOUT)} detik. "
                    "Periksa URL RTSP, kredensial, dan jaringan."))}
            return {"state": "starting", "error": None}
        if now - mtime > STALL_TIMEOUT:
            return {"state": "error", "error": "Stream dari kamera terhenti (playlist tidak diperbarui)."}
        return {"state": "running", "error": None}
    if r.error:
        return {"state": "error", "error": r.error}
    return {"state": "stopped", "error": None}


# --------------------------------------------------------------------------- API
def ensure(cam):
    """Pastikan relay berjalan (menjalankan/menjalankan ulang bila perlu); kembalikan status."""
    now = time.time()
    with _lock:
        r = _relays.get(cam["id"])
        if r is None:
            r = _relays[cam["id"]] = _Relay(cam)
        r.cam, r.last_touch = cam, now
        _reap(r)
        if r.alive():
            snap = _snapshot(r, now)
            if snap["state"] == "error":  # menggantung atau macet: matikan, jalankan ulang setelah jeda
                _stop(r)
                r.error, r.last_attempt = snap["error"], now
        if not r.alive() and now - r.last_attempt >= RESTART_BACKOFF:
            _spawn(r, now)
        snap = _snapshot(r, now)
        if snap["state"] == "running":
            r.error = None
        elif snap["state"] == "starting" and r.error:
            # Percobaan ulang sedang berjalan: tetap tampilkan galat sebelumnya agar UI tidak berkedip.
            snap = {"state": "error", "error": r.error}
        return snap


def touch(cam_id):
    """Tandai kamera sedang ditonton (mis. saat segmen HLS diminta) tanpa menjalankan apa pun."""
    with _lock:
        r = _relays.get(cam_id)
        if r is not None:
            r.last_touch = time.time()


def stop_all():
    with _lock:
        for r in _relays.values():
            _stop(r)


def _watch():
    while True:
        time.sleep(WATCHDOG_EVERY)
        idle = getattr(settings, "RTSP_IDLE_SECONDS", 0)
        if not idle:
            continue
        now = time.time()
        with _lock:
            for r in _relays.values():
                if r.alive() and now - r.last_touch > idle:
                    log.info("Relay RTSP %s dihentikan (tidak ada penonton %ss)", r.cam["id"], idle)
                    _stop(r)
                    r.error = None


def _ensure_watchdog():
    global _watchdog_started
    if not _watchdog_started:
        _watchdog_started = True
        threading.Thread(target=_watch, daemon=True, name="rtsp-relay-watchdog").start()
        atexit.register(stop_all)
