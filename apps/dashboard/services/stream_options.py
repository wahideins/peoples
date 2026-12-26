"""Pengaturan stream per kamera (hanya mode rtsp/m3u8, yang dibaca server).

Disimpan di kamera sebagai {"stream": {...}}; kunci yang tidak diisi = pakai bawaan (.env / pengaturan model).
  max_width    lebar maksimal video ke browser (px, 0 = ukuran asli). Frame lebih lebar diperkecil.
  min_width    lebar minimal yang diharapkan (px, 0 = tanpa peringatan). Sumber lebih kecil diberi peringatan; tidak dibesarkan.
  max_fps      batas fps kirim ke browser (1-60). Pembacaan dan deteksi tetap memakai semua frame.
  jpeg_quality kualitas JPEG ke browser (30-95).
  transport    "tcp" | "udp" (khusus RTSP).
  detect_fps   fps analisis deteksi untuk kamera ini (0,5-30); bawaan dari pengaturan model.
"""
from dataclasses import replace

from django.conf import settings


class OptionError(ValueError):
    pass


# kunci -> (tipe, minimum, maksimum, nol_berarti_matikan)
SPEC = {
    "max_width": (int, 160, 3840, True),
    "min_width": (int, 160, 3840, True),
    "max_fps": (float, 1.0, 60.0, False),
    "jpeg_quality": (int, 30, 95, False),
    "detect_fps": (float, 0.5, 30.0, False),
}
LABEL = {"max_width": "Lebar maksimal", "min_width": "Lebar minimal", "max_fps": "FPS maksimal",
         "jpeg_quality": "Kualitas JPEG", "detect_fps": "FPS deteksi"}
TRANSPORTS = ("tcp", "udp")


def _number(key, raw):
    kind, lo, hi, zero_ok = SPEC[key]
    if isinstance(raw, bool):
        raise OptionError(f"{LABEL[key]} harus berupa angka.")
    try:
        value = float(str(raw).replace(",", ".")) if isinstance(raw, str) else float(raw)
    except (TypeError, ValueError):
        raise OptionError(f"{LABEL[key]} harus berupa angka.") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise OptionError(f"{LABEL[key]} harus berupa angka.")
    if kind is int:
        if value != int(value):
            raise OptionError(f"{LABEL[key]} harus bilangan bulat.")
        value = int(value)
    if zero_ok and value == 0:
        return 0
    if not lo <= value <= hi:
        raise OptionError(f"{LABEL[key]} harus {'0 (tanpa batas) atau ' if zero_ok else ''}{lo:g}-{hi:g}.")
    return value


def validate(data):
    """Masukan form -> dict penimpaan yang bersih. Kunci kosong/None dibuang (= bawaan)."""
    if data in (None, ""):
        return {}
    if not isinstance(data, dict):
        raise OptionError("Pengaturan stream tidak valid.")
    out = {}
    for key in SPEC:
        raw = data.get(key)
        if raw is None or raw == "":
            continue
        out[key] = _number(key, raw)
    transport = data.get("transport")
    if transport not in (None, ""):
        if transport not in TRANSPORTS:
            raise OptionError("Transport harus tcp atau udp.")
        out["transport"] = transport
    if out.get("min_width") and out.get("max_width") and out["min_width"] > out["max_width"]:
        raise OptionError("Lebar minimal tidak boleh lebih besar dari lebar maksimal.")
    return out


def overrides(cam):
    """Penimpaan yang berlaku untuk kamera (tahan data rusak dari .env: kunci tidak valid diabaikan)."""
    raw = cam.get("stream")
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key in list(SPEC) + ["transport"]:
        try:
            one = validate({key: raw.get(key)})
        except OptionError:
            continue
        out.update(one)
    return out


def stream_config(cam, base):
    """StreamConfig efektif untuk kamera (bawaan + penimpaan)."""
    ov = overrides(cam)
    fields = {k: ov[k] for k in ("max_width", "min_width", "max_fps", "jpeg_quality", "transport") if k in ov}
    return replace(base, **fields) if fields else base


def defaults():
    """Nilai bawaan yang tampil sebagai petunjuk di form."""
    from . import model_settings

    s = settings.STREAM
    return {"max_width": s["max_width"], "min_width": 0, "max_fps": s["max_fps"], "jpeg_quality": s["jpeg_quality"],
            "transport": s["transport"], "detect_fps": model_settings.effective()["fps"]}
