"""Analitik di atas hasil deteksi+tracking: hitung lintas garis, zona, dwell, keadaan bergerak/diam.

Dwell: satu "kunjungan" = satu track berada terus-menerus di satu zona. Kunjungan dicatat saat track keluar dari
zona (atau menghilang) bila lamanya >= min_dwell_s zona itu. Statistik (jumlah, rata-rata, median, P90, maks)
dihitung dari kunjungan yang tercatat sejak server hidup.

Tanpa dependensi berat (hanya stdlib) supaya mudah diuji. Satu instance = satu kamera.
Titik acuan orang = tengah-bawah bbox (posisi kaki).
"""
import threading
from collections import deque

from .calibration import DEFAULT_MIN_DWELL

from .geometry import along, in_polygon, signed_distance, signed_side

DEAD_BAND = 0.015      # jarak (koord. norm.) dari garis yang harus dilewati agar dianggap benar-benar menyeberang
TRACK_TTL = 10.0       # detik tanpa terlihat sebelum track dilupakan
MOVE_SPEED = 0.02      # kecepatan (koord. norm./detik) di atas ini = bergerak
EVENT_KEEP = 200
VISIT_KEEP = 500       # durasi kunjungan terakhir per zona yang dipakai menghitung median/P90
RECENT_KEEP = 8        # kunjungan terbaru yang ditampilkan
PRESENT_WITHIN = 1.5   # track dianggap "sedang di zona" bila terlihat dalam sekian detik terakhir
MAX_ALONG = 0.15       # toleransi melewati ujung segmen garis


class _Track:
    __slots__ = ("id", "first", "last", "foot", "side", "speed", "zone", "zone_since", "trail", "auto_staff")

    def __init__(self, tid, t, foot):
        self.id, self.first, self.last, self.foot = tid, t, t, foot
        self.side = 0           # sisi stabil terakhir: +1 dalam, -1 luar, 0 belum ada
        self.speed = 0.0
        self.zone = None
        self.zone_since = t
        self.auto_staff = False  # pernah masuk zona khusus staf


ROLES = ("visitor", "staff", "owner")   # peran manual; "visitor" = paksa pengunjung (menimpa zona staf)
MAX_LABEL = 24
MAX_TAGS = 200


def _pct(sorted_vals, q):
    """Persentil dengan interpolasi linear; sorted_vals tidak kosong."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


class _ZoneAgg:
    __slots__ = ("visits", "total", "longest", "durations", "recent")

    def __init__(self):
        self.visits = 0
        self.total = 0.0
        self.longest = 0.0
        self.durations = deque(maxlen=VISIT_KEEP)
        self.recent = deque(maxlen=RECENT_KEEP)


class CameraAnalytics:
    def __init__(self):
        self._lock = threading.Lock()
        self.tracks = {}
        self.events = deque(maxlen=EVENT_KEEP)
        self._seq = 0
        self.total_in = 0
        self.total_out = 0
        self.last = {"ts": None, "detections": []}
        self.agg = {}          # id zona -> _ZoneAgg
        self.fps = None
        self.inference_ms = None
        self.message = None
        self.tags = {}         # id track -> {"role": ..., "label": ...}; hilang bersama track-nya

    def set_tag(self, tid, role, label=""):
        """Beri peran manual pada track yang sedang terlacak. role None/"auto" = hapus tanda (kembali otomatis).

        Mengembalikan False bila track tidak dikenal (sudah hilang dari pandangan)."""
        with self._lock:
            if tid not in self.tracks:
                return False
            if role in (None, "auto"):
                self.tags.pop(tid, None)
                return True
            if role not in ROLES:
                raise ValueError("peran tidak dikenal")
            if tid not in self.tags and len(self.tags) >= MAX_TAGS:
                raise ValueError("terlalu banyak tanda aktif")
            label = " ".join(str(label or "").split())[:MAX_LABEL]
            self.tags[tid] = {"role": role, "label": label}
            return True

    def _role(self, tr):
        tag = self.tags.get(tr.id)
        if tag:
            return None if tag["role"] == "visitor" else tag["role"]
        return "staff" if tr.auto_staff else None

    def update(self, t, people, calibration, fps=None, inference_ms=None, message=None):
        """people: daftar dict {id, bbox:[x,y,w,h], conf} berkoordinat norm. t = waktu capture (epoch detik)."""
        line, zones = calibration.get("line"), calibration.get("zones") or []
        zmap = {z["id"]: z for z in zones}
        with self._lock:
            dets = []
            for p in people:
                tid = p["id"]
                x, y, w, h = p["bbox"]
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
                zone = None
                for z in zones:
                    if in_polygon(foot, z["polygon"]):
                        zone = z
                        break
                if zone and zone.get("staff"):
                    tr.auto_staff = True
                role = self._role(tr)
                if role:
                    # Staff/Owner: tidak dihitung. Kunjungan zona yang sedang berjalan dibuang tanpa dicatat.
                    tr.zone, tr.zone_since, tr.side = None, t, 0
                    zid = zone["id"] if zone else None
                else:
                    if line:
                        self._line(tr, prev_foot, foot, line, t, new)
                    zid = zone["id"] if zone else None
                    if zid != tr.zone:
                        self._close_visit(tr, t, zmap, emit=True)   # keluar dari zona sebelumnya
                        if zone and not new:
                            self._event("zone", tr, t, zone["name"])
                        tr.zone, tr.zone_since = zid, t
                zname = zone["name"] if zone else None
                tag = self.tags.get(tid)
                dets.append({
                    "id": tid, "bbox": [round(v, 4) for v in p["bbox"]], "conf": round(float(p.get("conf", 0)), 2),
                    "gender": None, "age": None, "zone": zid, "zone_name": zname,
                    "dwell_s": round(t - tr.zone_since, 1) if zid and not role else 0.0,
                    "role": role, "label": (tag or {}).get("label", ""),
                    "state": "moving" if tr.speed > MOVE_SPEED else "standing",
                })
            for tid in [k for k, v in self.tracks.items() if t - v.last > TRACK_TTL]:
                self._close_visit(self.tracks[tid], self.tracks[tid].last, zmap, emit=False)  # hilang dari pandangan
                del self.tracks[tid]
                self.tags.pop(tid, None)
            self.last = {"ts": t, "detections": dets}
            if fps is not None:
                self.fps = fps
            if inference_ms is not None:
                self.inference_ms = inference_ms
            self.message = message

    # --- simpan / pulihkan hitungan (track dan kejadian sengaja tidak disimpan) ----------------
    def export_state(self):
        with self._lock:
            return {
                "total_in": self.total_in, "total_out": self.total_out,
                "zones": {zid: {"visits": g.visits, "total": g.total, "longest": g.longest,
                                "durations": list(g.durations), "recent": list(g.recent)} for zid, g in self.agg.items()},
            }

    def load_state(self, data):
        def num(v, default=0.0):
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else default

        with self._lock:
            self.total_in = int(num(data.get("total_in")))
            self.total_out = int(num(data.get("total_out")))
            self.agg = {}
            for zid, z in (data.get("zones") or {}).items():
                if not isinstance(z, dict):
                    continue
                g = self.agg[str(zid)] = _ZoneAgg()
                g.visits, g.total, g.longest = int(num(z.get("visits"))), num(z.get("total")), num(z.get("longest"))
                g.durations.extend(num(d) for d in (z.get("durations") or [])[-VISIT_KEEP:] if isinstance(d, (int, float)))
                g.recent.extend(r for r in (z.get("recent") or [])[-RECENT_KEEP:] if isinstance(r, dict))

    def reset_counts(self):
        """Mulai hari baru: nolkan hitungan masuk/keluar dan statistik dwell (track yang sedang terlihat dibiarkan)."""
        with self._lock:
            self.total_in = self.total_out = 0
            self.agg = {}

    def _close_visit(self, tr, end_t, zmap, emit):
        """Catat kunjungan zona yang baru selesai (bila cukup lama dan zonanya masih ada)."""
        zone = zmap.get(tr.zone) if tr.zone else None
        if zone is None:
            return
        dur = end_t - tr.zone_since
        if dur < zone.get("min_dwell_s", DEFAULT_MIN_DWELL) or dur <= 0:
            return
        g = self.agg.setdefault(zone["id"], _ZoneAgg())
        g.visits += 1
        g.total += dur
        g.longest = max(g.longest, dur)
        g.durations.append(dur)
        g.recent.appendleft({"id": tr.id, "dwell_s": round(dur, 1), "t": round(end_t, 3)})
        if emit:
            self._event("zone_out", tr, end_t, zone["name"], dwell_s=round(dur, 1))

    def zone_stats(self, zones, now=None):
        """Statistik dwell per zona (urutan sesuai konfigurasi). Detik; zona tanpa kunjungan bernilai 0."""
        with self._lock:
            ref = self.last["ts"]
            out = []
            for z in zones:
                if z.get("staff"):
                    continue   # zona khusus staf tidak punya statistik pengunjung
                g = self.agg.get(z["id"])
                inside = [t for t in self.tracks.values()
                          if t.zone == z["id"] and ref is not None and ref - t.last <= PRESENT_WITHIN]
                row = {
                    "id": z["id"], "name": z["name"], "min_dwell_s": z.get("min_dwell_s", DEFAULT_MIN_DWELL),
                    "inside": len(inside),
                    "longest_now_s": round(max((ref - t.zone_since for t in inside), default=0.0), 1),
                    "visits": 0, "avg_s": 0.0, "median_s": 0.0, "p90_s": 0.0, "max_s": 0.0, "total_s": 0.0, "recent": [],
                }
                if g and g.visits:
                    vals = sorted(g.durations)
                    row.update(visits=g.visits, avg_s=round(g.total / g.visits, 1), median_s=round(_pct(vals, 0.5), 1),
                               p90_s=round(_pct(vals, 0.9), 1), max_s=round(g.longest, 1), total_s=round(g.total, 1),
                               recent=list(g.recent))
                out.append(row)
            return out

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

    def _event(self, kind, tr, t, zone_name=None, **extra):
        self._seq += 1
        self.events.append({"key": f"{kind}-{tr.id}-{self._seq}", "t": round(t, 3), "type": kind, "id": tr.id,
                            "gender": None, "age": None, "zone_name": zone_name, **extra})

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
                "totals": {"in": self.total_in, "out": self.total_out,
                           "staff": 0 if stale else sum(1 for d in self.last["detections"] if d.get("role"))},
                "message": self.message or ("Menunggu frame dari kamera…" if self.last["ts"] is None else None),
            }
