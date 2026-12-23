"""Analitik di atas hasil deteksi+tracking: hitung lintas garis, zona, dwell, keadaan bergerak/diam.

Tanpa dependensi berat (hanya stdlib) supaya mudah diuji. Satu instance = satu kamera.
Titik acuan orang = tengah-bawah bbox (posisi kaki).
"""
import threading
from collections import deque

from .geometry import along, in_polygon, signed_distance, signed_side
from .zones import ZoneTracker

DEAD_BAND = 0.015      # jarak (koord. norm.) dari garis yang harus dilewati agar dianggap benar-benar menyeberang
TRACK_TTL = 10.0       # detik tanpa terlihat sebelum track dilupakan
MOVE_SPEED = 0.02      # kecepatan (koord. norm./detik) di atas ini = bergerak
EVENT_KEEP = 200
MAX_ALONG = 0.15       # toleransi melewati ujung segmen garis


class _Track:
    __slots__ = ("id", "first", "last", "foot", "side", "speed")

    def __init__(self, tid, t, foot):
        self.id, self.first, self.last, self.foot = tid, t, t, foot
        self.side = 0           # sisi stabil terakhir: +1 dalam, -1 luar, 0 belum ada
        self.speed = 0.0


class CameraAnalytics:
    def __init__(self):
        self._lock = threading.Lock()
        self.tracks = {}
        self.zone_stats = ZoneTracker()
        self.events = deque(maxlen=EVENT_KEEP)
        self._seq = 0
        self.total_in = 0
        self.total_out = 0
        self.last = {"ts": None, "detections": []}
        self.fps = None
        self.inference_ms = None
        self.message = None

    def update(self, t, people, calibration, fps=None, inference_ms=None, message=None):
        """people: daftar dict {id, bbox:[x,y,w,h], conf} berkoordinat norm. t = waktu capture (epoch detik)."""
        line, zones = calibration.get("line"), calibration.get("zones") or []
        with self._lock:
            dets = []
            self.zone_stats.sync(zones)
            self.zone_stats.expire(t)
            for p in people:
                tid = p["id"]
                x, y, w, h = bbox = [float(v) for v in p["bbox"]]  # detektor bisa memberi tipe numpy
                foot = (x + w / 2, y + h)
                tr = self.tracks.get(tid)
                new = tr is None
                if new:
                    tr = self.tracks[tid] = _Track(tid, t, foot)
                else:
                    dt = max(t - tr.last, 1e-3)
                    inst = ((foot[0] - tr.foot[0]) ** 2 + (foot[1] - tr.foot[1]) ** 2) ** 0.5 / dt
                    tr.speed = 0.6 * tr.speed + 0.4 * inst
                prev_foot = tr.foot
                tr.foot, tr.last = foot, t
                if line:
                    self._line(tr, prev_foot, foot, line, t, new)
                zone = None
                for z in zones:
                    if in_polygon(foot, z["polygon"]):
                        zone = z
                        break
                zid, dwell, entered = self.zone_stats.observe(t, tid, zone["id"] if zone else None)
                zname = next((z["name"] for z in zones if z["id"] == zid), None)
                if entered:
                    self._event("zone", tr, t, zname)
                dets.append({
                    "id": tid, "bbox": [round(v, 4) for v in bbox], "conf": round(float(p.get("conf", 0)), 2),
                    "gender": None, "age": None, "zone": zid, "zone_name": zname,
                    "dwell_s": round(dwell, 1),
                    "state": "moving" if tr.speed > MOVE_SPEED else "standing",
                })
            self.zone_stats.update_peaks()
            for tid in [k for k, v in self.tracks.items() if t - v.last > TRACK_TTL]:
                del self.tracks[tid]
            self.last = {"ts": t, "detections": dets}
            if fps is not None:
                self.fps = fps
            if inference_ms is not None:
                self.inference_ms = inference_ms
            self.message = message

    def _line(self, tr, prev, cur, line, t, new):
        a, b, ins = line["p1"], line["p2"], line["inside"]
        inside_sign = 1 if signed_side(ins, a, b) > 0 else -1
        d = signed_distance(cur, a, b) * inside_sign  # >0 = sisi dalam
        if d > DEAD_BAND:
            side = 1
        elif d < -DEAD_BAND:
            side = -1
        else:
            return  # zona mati: abaikan goyangan di dekat garis
        if tr.side and side != tr.side and -MAX_ALONG <= along(cur, a, b) <= 1 + MAX_ALONG:
            if side == 1:
                self.total_in += 1
                self._event("in", tr, t)
            else:
                self.total_out += 1
                self._event("out", tr, t)
        tr.side = side

    def _event(self, kind, tr, t, zone_name=None):
        self._seq += 1
        self.events.append({"key": f"{kind}-{tr.id}-{self._seq}", "t": round(t, 3), "type": kind, "id": tr.id,
                            "gender": None, "age": None, "zone_name": zone_name})

    def zone_summary(self, now, zones):
        with self._lock:
            return self.zone_stats.snapshot(now, zones)

    def overlay(self):
        """Salinan ringan hasil terakhir untuk menggambar di frame video: (deteksi, waktu frame)."""
        with self._lock:
            return list(self.last["detections"]), self.last["ts"]

    def snapshot(self, now, since=None):
        with self._lock:
            events = [e for e in self.events if since is None or e["t"] > since]
            stale = self.last["ts"] is None or now - self.last["ts"] > 3.0
            return {
                "ts": self.last["ts"] if self.last["ts"] is not None else round(now, 3),
                "now": round(now, 3),
                "source": "model",
                "simulated": False,
                "fps": self.fps,
                "inference_ms": self.inference_ms,
                "detections": [] if stale else list(self.last["detections"]),
                "events": events,
                "totals": {"in": self.total_in, "out": self.total_out},
                "message": self.message or ("Menunggu frame dari kamera…" if self.last["ts"] is None else None),
            }
