"""Simulasi hasil deteksi + tracking untuk mode demo (tanpa kamera/model sungguhan).

Orang-orang simulasi berjalan di denah lantai (koordinat 0..1, sama dengan ZONES di
mock_data), lalu diproyeksikan ke "pandangan kamera" sehingga menghasilkan bounding
box seperti keluaran detektor. Semuanya fungsi deterministik dari waktu, jadi server
tidak menyimpan state dan hasilnya konsisten di semua pemanggilan.

Kontrak JSON yang dihasilkan di sini (config() dan snapshot()) adalah yang harus
dipenuhi backend deteksi sungguhan; lihat README bagian "Kontrak data live".
"""
import bisect
import math
import random
import time
from functools import lru_cache

from .mock_data import AGE_BUCKETS, AGE_WEIGHTS, ZONES

FRAME_W, FRAME_H = 1280, 720
FPS = 25
POLL_MS = 250

SPAWN_EVERY = 5.0      # detik antar orang baru masuk
WALK_SPEED = 0.085     # satuan denah per detik
MAX_LIFE = 150.0       # batas atas lama seseorang berada di dalam (detik)
EVENT_WINDOW = 120.0   # kejadian lebih lama dari ini tidak dikirim
DWELL_STEP = 1.0       # resolusi penelusuran dwell (detik)

LINE_Y = 0.90          # garis hitung pintu (koordinat denah)
LINE_X = (0.0, 0.20)
FLOOR_FY_MAX = 1.08    # orang muncul sedikit di bawah batas denah (di luar pintu)


# --------------------------------------------------------------------------- geometri
def project(fx, fy):
    """Denah (0..1) -> koordinat frame ternormalisasi 0..1 (perspektif sederhana)."""
    s = 0.55 + 0.45 * fy
    return 0.5 + (fx - 0.5) * s, 0.30 + 0.65 * fy


def _quad(rect):
    x, y, w, h = rect
    return [list(map(_r4, project(px, py))) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]


def _r4(v):
    return round(v, 4)


def zone_at(fx, fy):
    for z in ZONES:
        x, y, w, h = z["rect"]
        if x <= fx < x + w and y <= fy < y + h:
            return z
    return None


def _bbox(fx, fy):
    """Bounding box [x, y, w, h] ternormalisasi untuk orang yang kakinya di (fx, fy)."""
    px, py = project(fx, fy)
    h = 0.11 + 0.20 * min(fy, 1.0)
    w = 0.4 * h * (FRAME_H / FRAME_W)
    x0, y0, x1, y1 = px - w / 2, py - h, px + w / 2, py
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)
    if x1 - x0 < 0.01 or y1 - y0 < 0.03:
        return None
    return [_r4(x0), _r4(y0), _r4(x1 - x0), _r4(y1 - y0)]


# --------------------------------------------------------------------------- agen
def _zone_rect(zid):
    return next(z["rect"] for z in ZONES if z["id"] == zid)


@lru_cache(maxsize=1024)
def _agent(k):
    """Satu orang simulasi: jalur (segmen jalan/berhenti), atribut, dan kejadian."""
    r = random.Random(f"agent|{k}")
    t0 = k * SPAWN_EVERY + r.uniform(0, 2.0)
    speed = WALK_SPEED * r.uniform(0.8, 1.25)
    door_in, door_out = r.uniform(0.05, 0.15), r.uniform(0.05, 0.15)

    def pick(zid, y_range=None):
        x, y, w, h = _zone_rect(zid)
        py = r.uniform(*y_range) if y_range else y + h * r.uniform(0.15, 0.85)
        return (x + w * r.uniform(0.15, 0.85), py)

    stops = [((door_in, FLOOR_FY_MAX - 0.02), 0, None), ((door_in, 0.80), 0, None)]
    stops.append((pick("retail"), r.uniform(5, 12), "retail"))
    if r.random() < 0.4:
        stops.append((pick("retail"), r.uniform(4, 9), "retail"))
    roll = r.random()
    if roll < 0.45:
        stops.append((pick("cafe"), r.uniform(12, 25), "cafe"))
    elif roll < 0.70:
        stops.append((pick("service"), r.uniform(5, 10), "service"))
    stops.append((pick("checkout", (0.76, 0.88)), r.uniform(5, 11), "checkout"))
    stops.append(((door_out, 0.80), 0, None))
    stops.append(((door_out, FLOOR_FY_MAX - 0.02), 0, None))

    segs, t, prev = [], 0.0, stops[0][0]
    for point, pause, zid in stops[1:]:
        dist = math.hypot(point[0] - prev[0], point[1] - prev[1])
        dur = max(0.5, dist / speed)
        segs.append((t, t + dur, prev, point, None, "move"))
        t += dur
        if pause > 0:
            segs.append((t, t + pause, point, point, zid, "pause"))
            t += pause
        prev = point

    crossings, zone_events = [], []
    for ts, te, a, b, zid, kind in segs:
        if kind == "pause":
            zone_events.append((t0 + ts, zid))
            continue
        (ax, ay), (bx, by) = a, b
        if (ay - LINE_Y) * (by - LINE_Y) < 0:
            s = (LINE_Y - ay) / (by - ay)
            if LINE_X[0] <= ax + s * (bx - ax) <= LINE_X[1]:
                crossings.append((t0 + ts + s * (te - ts), "in" if by < ay else "out"))

    gender = "pria" if r.random() < 0.48 else "wanita"
    age = r.choices(AGE_BUCKETS, weights=AGE_WEIGHTS[gender])[0]
    return {
        "k": k, "t0": t0, "life": t, "segs": segs, "ends": [s[1] for s in segs],
        "gender": gender, "age": age, "conf": r.uniform(0.80, 0.96),
        "crossings": crossings, "zone_events": zone_events,
    }


def _position(a, dt):
    i = min(bisect.bisect_right(a["ends"], dt), len(a["segs"]) - 1)
    ts, te, p, q, _zid, kind = a["segs"][i]
    if kind == "pause":
        return p[0] + 0.004 * math.sin(dt * 0.9 + a["k"]), p[1] + 0.004 * math.cos(dt * 0.7 + a["k"]), kind
    s = min(1.0, max(0.0, (dt - ts) / (te - ts)))
    return p[0] + s * (q[0] - p[0]), p[1] + s * (q[1] - p[1]), kind


def _zone_id(a, dt):
    fx, fy, _ = _position(a, dt)
    z = zone_at(fx, fy)
    return z["id"] if z else None


def _dwell(a, dt):
    """Lama (detik) orang ini berada di zona yang sekarang."""
    cur, start, t = _zone_id(a, dt), dt, dt
    while t - DWELL_STEP >= 0:
        t -= DWELL_STEP
        if _zone_id(a, t) != cur:
            break
        start = t
    return dt - start


# --------------------------------------------------------------------------- konfigurasi
def config():
    """Geometri tampilan kamera: bidang lantai, zona, dan garis hitung (koordinat 0..1)."""
    top = FLOOR_FY_MAX
    floor = [project(0, 0), project(1, 0), project(1, top), project(0, top)]
    return {
        "frame": {"w": FRAME_W, "h": FRAME_H},
        "poll_ms": POLL_MS,
        "floor": [[_r4(x), _r4(y)] for x, y in floor],
        "zones": [{"id": z["id"], "name": z["name"], "polygon": _quad(z["rect"])} for z in ZONES],
        "line": {
            "p1": [_r4(v) for v in project(LINE_X[0], LINE_Y)],
            "p2": [_r4(v) for v in project(LINE_X[1], LINE_Y)],
            "inside": [_r4(v) for v in project(0.1, 0.80)],
            "label": "Garis hitung pintu",
            "in_direction": "up",
        },
    }


# --------------------------------------------------------------------------- snapshot
def snapshot(now=None, since=None):
    """Hasil deteksi pada waktu `now` + kejadian setelah `since` (epoch detik)."""
    now = time.time() if now is None else now
    since = now - 30.0 if since is None else min(max(since, now - EVENT_WINDOW), now)

    k_hi = int(now // SPAWN_EVERY)
    k_lo = k_hi - int((MAX_LIFE + EVENT_WINDOW) // SPAWN_EVERY) - 2
    detections, events = [], []

    for k in range(k_lo, k_hi + 1):
        a = _agent(k)
        t0, life = a["t0"], a["life"]
        if t0 > now or t0 + life < since:
            continue

        for t, kind in a["crossings"]:
            if since < t <= now:
                events.append({"key": f"{k}:{kind}", "t": round(t, 2), "type": kind, "id": k % 1000,
                               "gender": a["gender"], "age": a["age"]})
        for n, (t, zid) in enumerate(a["zone_events"]):
            if since < t <= now:
                name = next(z["name"] for z in ZONES if z["id"] == zid)
                events.append({"key": f"{k}:z{n}", "t": round(t, 2), "type": "zone", "id": k % 1000,
                               "gender": a["gender"], "age": a["age"], "zone_name": name})

        dt = now - t0
        if not 0 <= dt <= life:
            continue
        fx, fy, kind = _position(a, dt)
        bbox = _bbox(fx, fy)
        if bbox is None:
            continue
        zone = zone_at(fx, fy)
        detections.append({
            "id": k % 1000,
            "bbox": bbox,
            "conf": round(min(0.99, max(0.5, a["conf"] + 0.04 * math.sin(now * 3 + k))), 2),
            "gender": a["gender"],
            "age": a["age"],
            "zone": zone["id"] if zone else None,
            "zone_name": zone["name"] if zone else "Lorong",
            "dwell_s": round(_dwell(a, dt), 1),
            "state": "standing" if kind == "pause" else "moving",
        })

    events.sort(key=lambda e: e["t"])
    detections.sort(key=lambda d: d["id"])
    return {
        "ts": round(now, 3),
        "source": "demo",
        "simulated": True,
        "fps": FPS,
        "inference_ms": int(30 + 12 * abs(math.sin(now * 0.7))),
        "detections": detections,
        "events": events[-40:],
        "message": None,
    }
