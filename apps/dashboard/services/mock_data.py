"""Data simulasi untuk dashboard (tahap front-end).

Semua fungsi mengembalikan dict yang siap di-JSON-kan. Nilai dibuat deterministik
per jam/menit (seed) sehingga grafik stabil antar refresh tetapi tetap terasa "hidup".
Struktur JSON di sini adalah kontrak antara backend dan front-end.
"""
import math
import random
from datetime import datetime, timedelta

OPEN_HOUR, CLOSE_HOUR = 8, 21  # jam operasional; CLOSE_HOUR = jam terakhir yang ditampilkan
DAYS_ID = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]

# Denah lantai dalam koordinat ternormalisasi 0..1: rect = [x, y, lebar, tinggi]
ZONES = [
    {"id": "entrance", "name": "Pintu Masuk", "rect": [0.00, 0.72, 0.20, 0.28]},
    {"id": "retail", "name": "Area Retail", "rect": [0.00, 0.00, 0.62, 0.68]},
    {"id": "cafe", "name": "Kafe", "rect": [0.66, 0.00, 0.34, 0.38]},
    {"id": "service", "name": "Service Desk", "rect": [0.66, 0.42, 0.34, 0.26]},
    {"id": "checkout", "name": "Kasir", "rect": [0.24, 0.72, 0.76, 0.28]},
]


def _rng(*parts):
    return random.Random("|".join(str(p) for p in parts))


def _hour_profile(hour):
    """Pola kunjungan harian: puncak siang (~12.30) dan sore (~18.00)."""
    return (
        14
        + 95 * math.exp(-((hour - 12.5) ** 2) / 5.0)
        + 85 * math.exp(-((hour - 18.0) ** 2) / 4.5)
    )


# --------------------------------------------------------------------------- traffic
def _today_hourly(now):
    last = max(OPEN_HOUR, min(now.hour, CLOSE_HOUR))
    labels, ins, outs = [], [], []
    for h in range(OPEN_HOUR, last + 1):
        r = _rng("hour", now.date(), h)
        frac = now.minute / 60.0 if h == now.hour else 1.0  # jam berjalan belum penuh
        i = int(_hour_profile(h) * r.uniform(0.9, 1.1) * frac)
        if h > OPEN_HOUR:
            o = int(_hour_profile(h - 1) * r.uniform(0.9, 1.1) * frac * 0.97)
        else:
            o = int(i * 0.15)
        labels.append(f"{h:02d}:00")
        ins.append(i)
        outs.append(o)
    return {"labels": labels, "in": ins, "out": outs}


def traffic(period="today", now=None):
    now = now or datetime.now()
    today = _today_hourly(now)
    if period != "7d":
        return {"period": "today", "unit": "jam", **today}

    labels, ins, outs = [], [], []
    for k in range(6, -1, -1):
        day = (now - timedelta(days=k)).date()
        labels.append(DAYS_ID[day.weekday()])
        if k == 0:
            ins.append(sum(today["in"]))
            outs.append(sum(today["out"]))
            continue
        r = _rng("day", day)
        weekend = day.weekday() >= 5
        total_in = int(r.uniform(900, 1250) * (1.25 if weekend else 1.0))
        ins.append(total_in)
        outs.append(int(total_in * r.uniform(0.97, 1.0)))
    return {"period": "7d", "unit": "hari", "labels": labels, "in": ins, "out": outs}


# --------------------------------------------------------------------------- queue
# (nama lajur, rata-rata menit layanan per orang)
LANES = [("Kasir 1", 1.6), ("Kasir 2", 1.9), ("Kasir 3", 2.2), ("Service Desk", 3.4)]


def _lane_length(lane_idx, minute_idx):
    dt = datetime.fromtimestamp(minute_idx * 60)
    r = _rng("q", lane_idx, minute_idx)
    scale = 0.6 + _hour_profile(dt.hour) / 120.0
    base = 3.5 + 3.0 * math.sin(minute_idx / 9.0 + lane_idx * 1.7) + 2.0 * math.sin(
        minute_idx / 23.0 + lane_idx
    )
    return max(0, int(round(base * scale + r.uniform(-1.2, 1.2))))


def _status(wait_min):
    if wait_min <= 3:
        return "lancar"
    if wait_min <= 7:
        return "sedang"
    return "padat"


def _lane_snapshot(lane_idx, minute_idx):
    name, per_person = LANES[lane_idx]
    length = _lane_length(lane_idx, minute_idx)
    r = _rng("w", lane_idx, minute_idx)
    wait = round(length * per_person * r.uniform(0.9, 1.1), 1)
    return {"name": name, "length": length, "wait_min": wait, "status": _status(wait)}


def queue(now=None):
    now = now or datetime.now()
    now_min = int(now.timestamp() // 60)
    lanes = [_lane_snapshot(i, now_min) for i in range(len(LANES))]

    labels, lengths, waits = [], [], []
    for k in range(29, -1, -1):
        m = now_min - k
        snaps = [_lane_snapshot(i, m) for i in range(len(LANES))]
        active = [s["wait_min"] for s in snaps if s["length"] > 0]
        labels.append(datetime.fromtimestamp(m * 60).strftime("%H:%M"))
        lengths.append(sum(s["length"] for s in snaps))
        waits.append(round(sum(active) / len(active), 1) if active else 0)

    active_now = [l["wait_min"] for l in lanes if l["length"] > 0]
    return {
        "lanes": lanes,
        "total": sum(l["length"] for l in lanes),
        "avg_wait": round(sum(active_now) / len(active_now), 1) if active_now else 0,
        "max_wait": max(l["wait_min"] for l in lanes),
        "history": {"labels": labels, "length": lengths, "wait": waits},
    }


# --------------------------------------------------------------------------- dwell
# id: (rata-rata, median, p90, pengunjung) dalam menit
DWELL_BASE = {
    "entrance": (1.3, 1.0, 2.6, 1180),
    "retail": (14.8, 11.5, 33.0, 840),
    "cafe": (22.5, 18.0, 46.0, 410),
    "service": (6.7, 5.2, 14.0, 270),
    "checkout": (4.4, 3.5, 9.0, 690),
}


def dwell(now=None):
    now = now or datetime.now()
    r = _rng("dwell", now.date(), now.hour, now.minute // 5)
    zones = []
    for z in ZONES:
        avg, med, p90, visitors = DWELL_BASE[z["id"]]
        j = r.uniform(0.95, 1.05)
        zones.append(
            {
                "id": z["id"],
                "name": z["name"],
                "avg": round(avg * j, 1),
                "median": round(med * j, 1),
                "p90": round(p90 * j, 1),
                "visitors": int(visitors * r.uniform(0.97, 1.03)),
            }
        )
    return {"zones": zones}


# --------------------------------------------------------------------------- demographics
AGE_BUCKETS = ["0–12", "13–17", "18–24", "25–34", "35–44", "45–54", "55+"]
_AGE_W_MALE = [0.04, 0.06, 0.17, 0.24, 0.20, 0.15, 0.14]
_AGE_W_FEMALE = [0.05, 0.07, 0.19, 0.27, 0.19, 0.13, 0.10]
AGE_WEIGHTS = {"pria": _AGE_W_MALE, "wanita": _AGE_W_FEMALE}  # dipakai juga oleh live_sim


def demographics(period="today", now=None):
    now = now or datetime.now()
    total = sum(traffic(period, now)["in"])
    r = _rng("demo", period, now.date(), now.hour)
    male = [int(total * 0.47 * w * r.uniform(0.95, 1.05)) for w in _AGE_W_MALE]
    female = [int(total * 0.50 * w * r.uniform(0.95, 1.05)) for w in _AGE_W_FEMALE]
    unknown = max(0, total - sum(male) - sum(female))
    return {
        "total": total,
        "gender": {
            "labels": ["Pria", "Wanita", "Tidak terdeteksi"],
            "values": [sum(male), sum(female), unknown],
        },
        "age": {"labels": AGE_BUCKETS, "male": male, "female": female},
        "avg_confidence": round(r.uniform(0.84, 0.89), 2),
        "note": "Perkiraan agregat dari model visual; tidak menyimpan identitas individu.",
    }


# --------------------------------------------------------------------------- heatmap
COLS, ROWS = 48, 30
ASPECT = 1.6  # lebar:tinggi denah, dipakai agar sebaran Gaussian tampak bulat
# (cx, cy, sigma, bobot) — sigma dalam satuan tinggi denah
HOTSPOTS = [
    (0.10, 0.86, 0.06, 1.00),  # pintu masuk
    (0.14, 0.62, 0.07, 0.60),  # jalur masuk ke retail
    (0.22, 0.38, 0.10, 0.55),
    (0.38, 0.28, 0.09, 0.45),
    (0.45, 0.55, 0.09, 0.50),
    (0.82, 0.20, 0.08, 0.80),  # kafe
    (0.84, 0.55, 0.06, 0.55),  # service desk
    (0.36, 0.86, 0.05, 0.80),  # kasir
    (0.52, 0.86, 0.05, 0.85),
    (0.68, 0.86, 0.05, 0.70),
]


def heatmap(period="today", now=None):
    now = now or datetime.now()
    r = _rng("heat", period, now.date(), now.hour, now.minute // 2)
    weights = [w * r.uniform(0.85, 1.15) for (_, _, _, w) in HOTSPOTS]

    raw = []
    for row in range(ROWS):
        y = (row + 0.5) / ROWS
        for col in range(COLS):
            x = (col + 0.5) / COLS
            v = 0.02
            for (cx, cy, sigma, _), w in zip(HOTSPOTS, weights):
                d2 = ((x - cx) * ASPECT) ** 2 + (y - cy) ** 2
                v += w * math.exp(-d2 / (2 * sigma**2))
            raw.append(v)
    peak = max(raw)
    values = [round(v / peak, 3) for v in raw]

    zones = []
    for z in ZONES:
        zx, zy, zw, zh = z["rect"]
        cells = [
            values[row * COLS + col]
            for row in range(ROWS)
            for col in range(COLS)
            if zx <= (col + 0.5) / COLS < zx + zw and zy <= (row + 0.5) / ROWS < zy + zh
        ]
        density = round(sum(cells) / len(cells), 3) if cells else 0
        zones.append({"id": z["id"], "name": z["name"], "rect": z["rect"], "density": density})

    return {"cols": COLS, "rows": ROWS, "aspect": ASPECT, "values": values, "zones": zones}


# --------------------------------------------------------------------------- summary
def summary(period="today", now=None):
    now = now or datetime.now()
    t = traffic(period, now)
    today = _today_hourly(now)
    q = queue(now)

    total_in, total_out = sum(t["in"]), sum(t["out"])
    inside = max(0, sum(today["in"]) - sum(today["out"]))

    r = _rng("cmp", period, now.date())
    prev_in = max(1, total_in / r.uniform(0.9, 1.15))
    prev_out = max(1, total_out / r.uniform(0.9, 1.15))

    peak_idx = max(range(len(t["in"])), key=lambda i: t["in"][i])
    return {
        "period": t["period"],
        "updated_at": now.isoformat(timespec="seconds"),
        "compare_label": "vs 7 hari lalu" if period == "7d" else "vs kemarin",
        "total_in": total_in,
        "total_out": total_out,
        "in_delta_pct": round((total_in / prev_in - 1) * 100, 1),
        "out_delta_pct": round((total_out / prev_out - 1) * 100, 1),
        "inside": inside,
        "queue_total": q["total"],
        "avg_wait": q["avg_wait"],
        "peak_label": t["labels"][peak_idx],
        "peak_kind": "Hari tersibuk" if period == "7d" else "Jam tersibuk",
        "peak_value": t["in"][peak_idx],
    }
