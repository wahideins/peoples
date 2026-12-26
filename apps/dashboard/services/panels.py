"""Konteks panel: mengubah data analitik menjadi struktur siap-render untuk template (tanpa JS grafik).

Semua grafik digambar server sebagai HTML/CSS/SVG; JS hanya mengganti potongan HTML panel.
"""
from . import cameras, mock_data
from . import dwell as dwell_service

RANGES = [{"key": "today", "label": "Hari ini"}, {"key": "7d", "label": "7 hari"}]
RANGE_KEYS = [r["key"] for r in RANGES]
DEFAULT_RANGE = "today"

STATUS_LABEL = {"lancar": "Lancar", "sedang": "Sedang", "padat": "Padat"}
LEVEL_LABEL = {"lancar": "Live", "padat": "Menghubungkan", "macet": "Gangguan", "unknown": "Siap"}


def clean_range(value):
    return value if value in RANGE_KEYS else DEFAULT_RANGE


def _fmt(value, digits=1):
    return f"{value:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _int(value):
    return f"{int(value):,}".replace(",", ".")


def _nice_max(value):
    if value <= 0:
        return 10
    step = 10 ** (len(str(int(value))) - 1)
    for m in (1, 2, 2.5, 5, 10):
        if value <= m * step:
            return int(m * step)
    return int(10 * step)


def _sec(s):
    s = float(s)
    return f"{round(s)} dtk" if s < 60 else f"{int(s // 60)}:{int(s % 60):02d}"


# ------------------------------------------------------------------ kamera
def camera_level(cam):
    """Tingkat status untuk titik warna pada tab kamera."""
    if cam["mode"] not in cameras.SERVER_MODES:
        return "lancar" if cam["mode"] == "demo" else "unknown"
    from ..streaming import get_manager

    reader = get_manager().get(cam["id"])
    if reader is None:
        return "unknown"
    state = reader.status().state
    return {"live": "lancar", "connecting": "padat", "idle": "padat"}.get(state, "macet")


def camera_tabs(active_id):
    items = []
    for cam in cameras.all_cameras():
        level = camera_level(cam)
        items.append({
            "id": cam["id"], "short": cam.get("name", cam["id"]), "level": level,
            "level_label": LEVEL_LABEL[level], "active": cam["id"] == active_id,
        })
    return items


def pick_camera(requested):
    ids = [c["id"] for c in cameras.all_cameras()]
    if requested in ids:
        return requested
    return ids[0] if ids else ""


# ------------------------------------------------------------------ analitik
def kpi(period):
    s = mock_data.summary(period)

    def delta(pct, tone):
        return {"pct": _fmt(abs(pct)), "up": pct >= 0, "tone": tone}

    return {
        "visitors_in": _int(s["total_in"]), "visitors_out": _int(s["total_out"]), "inside": _int(s["inside"]),
        "queue": _int(s["queue_total"]), "peak": s["peak_label"], "peak_kind": s["peak_kind"],
        "in_delta": delta(s["in_delta_pct"], "good"), "out_delta": delta(s["out_delta_pct"], "neutral"),
        "compare": s["compare_label"], "avg_wait": _fmt(s["avg_wait"]), "peak_value": _int(s["peak_value"]),
    }


def traffic(period):
    t = mock_data.traffic(period)
    y_max = _nice_max(max(t["in"] + t["out"] + [1]))
    bars = []
    for label, vin, vout in zip(t["labels"], t["in"], t["out"]):
        bars.append({
            "in_h": round(vin / y_max * 100, 1), "out_h": round(vout / y_max * 100, 1),
            "title": f"{label}: masuk {vin}, keluar {vout}",
        })
    step = 1 if len(t["labels"]) <= 8 else 3
    return {
        "bars": bars, "y_max": y_max, "y_mid": y_max // 2, "x_labels": t["labels"][::step],
        "unit": "Total per hari, 7 hari terakhir" if t["unit"] == "hari" else "Total per jam, hari ini",
        "total_in": _int(sum(t["in"])), "total_out": _int(sum(t["out"])),
    }


def demographics(period):
    d = mock_data.demographics(period)
    total = sum(d["gender"]["values"]) or 1
    keys = ["male", "female", "unknown"]
    gender = [
        {"key": k, "label": lab, "pct": round(v / total * 100, 1), "pct_text": _fmt(v / total * 100)}
        for k, lab, v in zip(keys, d["gender"]["labels"], d["gender"]["values"])
    ]
    peak = max(d["age"]["male"] + d["age"]["female"] + [1])
    age = [
        {"label": lab, "male": m, "female": f, "male_h": round(m / peak * 100, 1), "female_h": round(f / peak * 100, 1)}
        for lab, m, f in zip(d["age"]["labels"], d["age"]["male"], d["age"]["female"])
    ]
    return {"total": _int(d["total"]), "gender": gender, "age": age, "note": d["note"],
            "confidence": round(d["avg_confidence"] * 100)}


def queue():
    q = mock_data.queue()
    max_len = max(12, *[l["length"] for l in q["lanes"]])
    lanes = [{**l, "pct": round(l["length"] / max_len * 100), "status_label": STATUS_LABEL[l["status"]],
              "wait_text": _fmt(l["wait_min"])} for l in q["lanes"]]
    h = q["history"]
    y_max = _nice_max(max(h["length"] + [1]))
    bars = [{"h": round(v / y_max * 100, 1), "title": f"{lab}: {v} orang"} for lab, v in zip(h["labels"], h["length"])]
    return {"lanes": lanes, "bars": bars, "y_max": y_max, "y_mid": y_max // 2,
            "x_labels": [h["labels"][0], h["labels"][len(h["labels"]) // 2], h["labels"][-1]],
            "avg_wait": _fmt(q["avg_wait"]), "total": q["total"]}


def dwell(camera_id):
    d = dwell_service.payload(camera_id)
    real = d["source"] == "model"
    fmt = _sec if real else (lambda v: _fmt(v))
    peak = max([z["avg"] for z in d["zones"]] + [0.0001])
    rows = [{"name": z["name"], "visitors": _int(z["visitors"]), "avg": fmt(z["avg"]), "median": fmt(z["median"]),
             "p90": fmt(z["p90"]), "pct": round(z["avg"] / peak * 100, 1)} for z in d["zones"]]
    return {"real": real, "rows": rows, "camera_name": d.get("camera_name", ""), "unit": d["unit"]}


def _ramp(v):
    stops = [(0.0, (37, 99, 235, 0.0)), (0.2, (37, 99, 235, 0.35)), (0.45, (56, 189, 248, 0.75)),
             (0.65, (250, 204, 21, 0.85)), (0.82, (249, 115, 22, 0.9)), (1.0, (220, 38, 38, 0.95))]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if v <= b:
            t = (v - a) / (b - a) if b > a else 0
            c = [ca[i] + (cb[i] - ca[i]) * t for i in range(4)]
            return f"rgb({round(c[0])} {round(c[1])} {round(c[2])} / {c[3]:.2f})"
    return "rgb(220 38 38 / 0.95)"


def heatmap(period):
    h = mock_data.heatmap(period)
    cols, rows = h["cols"], h["rows"]
    cells = [{"x": i % cols, "y": i // cols, "fill": _ramp(v)} for i, v in enumerate(h["values"]) if v > 0.04]
    zones = [{"name": z["name"], "x": z["rect"][0] * cols, "y": z["rect"][1] * rows, "w": z["rect"][2] * cols,
              "h": z["rect"][3] * rows, "pct": round(z["density"] * 100)} for z in h["zones"]]
    return {"cols": cols, "rows": rows, "aspect": h["aspect"], "cells": cells, "zones": zones,
            "ranking": sorted(zones, key=lambda z: -z["pct"])}


def build(camera_id, period):
    """Konteks lengkap untuk semua panel (panel hanya memakai bagian yang ia butuhkan)."""
    return {
        "camera_id": camera_id, "ranges": [{**r, "active": r["key"] == period} for r in RANGES], "period": period,
        "cameras": camera_tabs(camera_id),
    }
