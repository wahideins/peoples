"""Statistik zona: jumlah orang saat ini, lama tinggal per orang, dan hot zone. Hanya stdlib.

Lama tinggal dihitung per "kunjungan" (satu ID berada di satu zona):
- pindah zona (termasuk keluar) baru diakui bila bertahan CONFIRM_S detik, sehingga orang yang
  bergoyang di batas zona tidak mengulang timer;
- orang yang hilang dari deteksi lebih dari LOST_S detik dianggap selesai pada saat terakhir terlihat.
Data disimpan di memori: hilang saat server dimulai ulang.
"""
from collections import deque
from statistics import median

CONFIRM_S = 1.0
LOST_S = 3.0
HISTORY = 1000  # durasi kunjungan selesai per zona (untuk rata-rata & median)


class _Person:
    __slots__ = ("zone", "since", "cand", "cand_since", "seen")

    def __init__(self, zone, t):
        self.zone, self.since = None, t
        self.cand, self.cand_since = zone, t
        self.seen = t


class _Zone:
    def __init__(self, polygon):
        self.polygon = polygon
        self.visits = 0
        self.peak = 0
        self.done_s = 0.0   # total detik-orang dari kunjungan selesai
        self.longest = 0.0
        self.history = deque(maxlen=HISTORY)

    def close(self, seconds):
        self.done_s += seconds
        self.longest = max(self.longest, seconds)
        self.history.append(seconds)


class ZoneTracker:
    """Tidak thread-safe: pemanggil (CameraAnalytics) yang memegang kunci."""

    def __init__(self):
        self.zones = {}
        self.people = {}

    def sync(self, zones):
        """Samakan dengan kalibrasi. Zona yang dihapus atau digambar ulang mulai dari nol."""
        wanted = {z["id"]: z["polygon"] for z in zones}
        for zid in list(self.zones):
            if wanted.get(zid) != self.zones[zid].polygon:
                del self.zones[zid]
                for p in self.people.values():
                    if p.zone == zid:
                        p.zone = None
                    if p.cand == zid:
                        p.cand = None
        for zid, polygon in wanted.items():
            self.zones.setdefault(zid, _Zone(polygon))

    def expire(self, now):
        for tid, p in list(self.people.items()):
            if now - p.seen > LOST_S:
                if p.zone in self.zones:
                    self.zones[p.zone].close(p.seen - p.since)
                del self.people[tid]

    def observe(self, t, tid, zid):
        """Catat posisi satu orang. Kembalikan (zona_terkonfirmasi, detik, baru_masuk)."""
        p = self.people.get(tid)
        if p is None:
            p = self.people[tid] = _Person(zid, t)
        p.seen = t
        entered = False
        if zid == p.zone:
            p.cand, p.cand_since = zid, t
        else:
            if zid != p.cand:
                p.cand, p.cand_since = zid, t
            if t - p.cand_since >= CONFIRM_S:
                if p.zone in self.zones:
                    self.zones[p.zone].close(p.cand_since - p.since)
                p.zone, p.since = zid, p.cand_since
                if zid in self.zones:
                    self.zones[zid].visits += 1
                    entered = True
        return p.zone, (t - p.since if p.zone else 0.0), entered

    def update_peaks(self):
        for zid, zone in self.zones.items():
            zone.peak = max(zone.peak, sum(p.zone == zid for p in self.people.values()))

    def snapshot(self, now, zones):
        """Ringkasan per zona, urut sesuai kalibrasi. Hot zone = total waktu-orang terbesar."""
        self.sync(zones)
        self.expire(now)
        rows = []
        for z in zones:
            zone = self.zones[z["id"]]
            # dihitung sampai terakhir terlihat, agar stream putus tidak menggelembungkan angka
            active = {tid: p.seen - p.since for tid, p in self.people.items() if p.zone == z["id"]}
            durations = list(zone.history) + list(active.values())
            rows.append({
                "id": z["id"], "name": z["name"], "count": len(active), "peak": zone.peak,
                "visits": zone.visits,
                "avg_s": round(sum(durations) / len(durations), 1) if durations else 0.0,
                "median_s": round(median(durations), 1) if durations else 0.0,
                "max_s": round(max([zone.longest, *active.values()]), 1),
                "total_s": round(zone.done_s + sum(active.values()), 1),
                "people": [{"id": tid, "dwell_s": round(s, 1)} for tid, s in sorted(active.items())],
                "hot": False,
            })
        best = max(rows, key=lambda r: r["total_s"], default=None)
        if best and best["total_s"] > 0:
            best["hot"] = True
        return rows
