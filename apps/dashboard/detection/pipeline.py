"""Pipeline deteksi satu kamera: frame terbaru -> model+tracker -> analitik, di thread sendiri.

Meniru pola TrafficSense: pembaca video memanggil `submit(frame)` untuk tiap frame, pipeline hanya menerima
frame bila sudah waktunya dan pekerja tidak sibuk (frame lain dibuang, jadi model yang lambat tidak menumpuk
antrean maupun memperlambat video). `annotate(frame)` menggambar hasil terakhir langsung di frame yang akan
dikirim ke browser.
"""
import logging
import threading
import time
from dataclasses import dataclass

from .analytics import CameraAnalytics
from . import state as state_store
from .calibration import CalibrationStore
from .model import DetectorUnavailable

LOG = logging.getLogger(__name__)

LOADING, RUNNING, UNAVAILABLE, ERROR, STOPPED = "loading", "running", "unavailable", "error", "stopped"
MAX_CONSECUTIVE_ERRORS = 5
SAVE_INTERVAL = 30.0  # detik antar penyimpanan data analitik
RESET_GAP_S = 5.0   # jeda antar-frame sebesar ini dianggap stream tersambung ulang: lupakan pelacak

# Warna (BGR) kotak per keadaan.
COLOR_MOVING = (94, 197, 34)     # hijau
COLOR_STANDING = (246, 130, 59)  # biru
LINE_COLOR = (248, 189, 56)
ZONE_COLOR = (255, 255, 255)
STAFF_ZONE_COLOR = (166, 184, 20)   # teal (BGR)
ROLE_COLOR = {"staff": (166, 184, 20), "owner": (247, 85, 168)}   # BGR: teal, ungu
ROLE_TEXT = {"staff": "Staff", "owner": "Owner"}


@dataclass(frozen=True)
class PipelineStatus:
    state: str = LOADING
    message: str = ""


class DetectionPipeline:
    def __init__(self, cam_id, detector_factory, config, *, clock=time.time):
        self.code = cam_id
        self._detector_factory = detector_factory
        self._config = config
        self._clock = clock
        self.analytics = CameraAnalytics()
        self.calib = CalibrationStore(config["calibration_dir"], cam_id)

        self._cond = threading.Condition()
        self._pending = None  # (frame, waktu)
        self._last_accept = 0.0
        self._busy = False
        self._stopping = False
        self._thread = None
        self._status = PipelineStatus(LOADING, "Memuat model deteksi…")
        self._times = []
        self._state_dir = config.get("state_dir")
        self._last_save = time.monotonic()
        self._day = self._today()
        self._loaded = False   # simpan hanya setelah data lama dipulihkan, agar tidak menimpa dengan data kosong

    def _today(self):
        return time.strftime("%Y-%m-%d", time.localtime(self._clock()))

    def _save_state(self):
        self._last_save = time.monotonic()
        if not self._state_dir or not self._loaded:
            return
        try:
            state_store.save(self._state_dir, self.code, {"day": self._day, **self.analytics.export_state()})
        except Exception:  # noqa: BLE001  (gagal simpan tidak boleh menghentikan deteksi)
            LOG.warning("Kamera %s: gagal menyimpan data analitik", self.code, exc_info=True)

    def _load_state(self):
        data = state_store.load(self._state_dir, self.code) if self._state_dir else None
        if data and data.get("day") == self._day:   # hitungan hanya berlaku untuk hari yang sama
            self.analytics.load_state(data)

    # --- siklus hidup ---------------------------------------------------------
    def start(self):
        with self._cond:
            if self._thread is not None:
                return
            self._thread = threading.Thread(target=self._run, name=f"detect-{self.code}", daemon=True)
            self._thread.start()

    def stop(self):
        with self._cond:
            self._stopping = True
            self._cond.notify_all()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        self._save_state()
        self._set(STOPPED, "Dihentikan.")

    def status(self):
        with self._cond:
            return self._status

    @property
    def active(self):
        """True bila pipeline masih berjalan/memuat (kamera perlu dijaga tetap menyala)."""
        return self.status().state in (LOADING, RUNNING, ERROR)

    def _set(self, state, message=""):
        with self._cond:
            self._status = PipelineStatus(state, message)

    # --- dari thread pembaca video -----------------------------------------------
    def submit(self, frame):
        if self._stopping or self.status().state not in (LOADING, RUNNING):
            return
        now = time.monotonic()
        with self._cond:
            if self._busy or self._pending is not None:
                return
            if now - self._last_accept < 1.0 / self._config["fps"]:
                return
            self._last_accept = now
            self._pending = (frame.copy(), self._clock())
            self._cond.notify_all()

    def annotate(self, frame):
        """Gambar zona, garis hitung, dan kotak orang pada frame (di tempat)."""
        if self.status().state != RUNNING:
            return
        import cv2

        h, w = frame.shape[:2]
        thick = max(1, round(w / 640))
        font = 0.4 + w / 2400.0
        calib = self.calib.get()

        for z in calib.get("zones") or []:
            pts = [[int(x * w), int(y * h)] for x, y in z["polygon"]]
            import numpy as np
            zc = STAFF_ZONE_COLOR if z.get("staff") else ZONE_COLOR
            cv2.polylines(frame, [np.array(pts, np.int32)], True, zc, 1, cv2.LINE_AA)
            cv2.putText(frame, z["name"] + (" (staf)" if z.get("staff") else ""), (pts[0][0] + 4, pts[0][1] + 16),
                        cv2.FONT_HERSHEY_SIMPLEX, font, zc, 1, cv2.LINE_AA)

        line = calib.get("line")
        if line:
            p1 = (int(line["p1"][0] * w), int(line["p1"][1] * h))
            p2 = (int(line["p2"][0] * w), int(line["p2"][1] * h))
            cv2.line(frame, p1, p2, LINE_COLOR, thick + 1, cv2.LINE_AA)
            mx, my = (p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2          # panah menuju sisi "dalam"
            ix, iy = line["inside"][0] * w - mx, line["inside"][1] * h - my
            dx, dy = p2[0] - p1[0], p2[1] - p1[1]
            n = (dx * dx + dy * dy) ** 0.5 or 1.0
            nx, ny = -dy / n, dx / n
            if nx * ix + ny * iy < 0:
                nx, ny = -nx, -ny
            tip = (int(mx + nx * 36), int(my + ny * 36))
            cv2.arrowedLine(frame, (mx, my), tip, LINE_COLOR, thick + 1, cv2.LINE_AA, tipLength=0.35)
            cv2.putText(frame, f'{line["label"]}: panah = masuk', (min(p1[0], p2[0]) + 4, min(p1[1], p2[1]) - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, font, LINE_COLOR, 1, cv2.LINE_AA)

        dets, ts = self.analytics.overlay()
        if ts is None or self._clock() - ts > 3.0:   # data basal: jangan menempelkan kotak lama
            return
        for d in dets:
            x, y, bw, bh = d["bbox"]
            x1, y1, x2, y2 = int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h)
            role = d.get("role")
            color = ROLE_COLOR.get(role) or (COLOR_MOVING if d["state"] == "moving" else COLOR_STANDING)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thick + 1)
            label = f'#{d["id"]}'
            if role:
                label += f' {d.get("label") or ROLE_TEXT[role]}'
                if d.get("label"):
                    label += f' ({ROLE_TEXT[role]})'
            elif d.get("zone_name"):
                label += f' {d["zone_name"]} {int(d["dwell_s"])}s'
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font, 1)
            cv2.rectangle(frame, (x1, max(0, y1 - th - 6)), (x1 + tw + 6, y1), color, -1)
            cv2.putText(frame, label, (x1 + 3, max(th, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, font, (255, 255, 255), 1, cv2.LINE_AA)

    # --- hasil untuk API ------------------------------------------------------------
    def frame(self, since=None):
        snap = self.analytics.snapshot(self._clock(), since)
        st = self.status()
        if st.state != RUNNING:
            snap["message"] = st.message
        calib = self.calib.get()
        snap["calibration"] = calib
        snap["zone_stats"] = self.analytics.zone_stats(calib.get("zones") or [])
        return snap

    def zone_stats(self):
        return self.analytics.zone_stats(self.calib.get().get("zones") or [])

    # --- thread pekerja ---------------------------------------------------------------
    def _run(self):
        try:
            detector = self._detector_factory(self._config)
        except DetectorUnavailable as exc:
            self._set(UNAVAILABLE, str(exc))
            return
        except Exception:  # noqa: BLE001
            LOG.exception("Kamera %s: gagal membuat detektor", self.code)
            self._set(UNAVAILABLE, "Detektor gagal dimuat. Lihat log server.")
            return
        self._load_state()
        self._loaded = True
        self._set(RUNNING)

        errors, last_t = 0, None
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._pending is not None or self._stopping)
                if self._stopping:
                    return
                frame, t = self._pending
                self._pending = None
                self._busy = True
            try:
                if last_t is not None and t - last_t > RESET_GAP_S and hasattr(detector, "reset"):
                    detector.reset()
                last_t = t
                people, ms = detector.detect(frame)
                now = time.time()
                self._times = [x for x in self._times if now - x < 5] + [now]
                fps = round((len(self._times) - 1) / (now - self._times[0]), 1) if len(self._times) > 1 else None
                calib = self.calib.get()
                msg = f"Kalibrasi tidak valid ({self.calib.error}); memakai yang lama." if self.calib.error else None
                self.analytics.update(t, people, calib, fps=fps, inference_ms=round(ms, 1), message=msg)
                today = self._today()
                if today != self._day:                      # pergantian hari: hitungan mulai dari nol
                    self._day = today
                    self.analytics.reset_counts()
                    self._save_state()
                elif time.monotonic() - self._last_save >= SAVE_INTERVAL:
                    self._save_state()
                errors = 0
            except Exception:  # noqa: BLE001
                errors += 1
                LOG.exception("Kamera %s: inferensi gagal (%d)", self.code, errors)
                if errors >= MAX_CONSECUTIVE_ERRORS:
                    self._set(ERROR, "Inferensi berulang kali gagal. Lihat log server.")
                    errors = 0
            finally:
                with self._cond:
                    self._busy = False
