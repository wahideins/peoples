"""Pengaturan model deteksi yang bisa diubah dari halaman Pengaturan.

Nilai bawaan datang dari .env (settings.DETECTOR); perubahan dari UI disimpan di settings.MODEL_SETTINGS_FILE
(data/model.json) dan menimpa bawaan itu. Model hanya bisa dipilih dari folder models/ (berkas .onnx/.pt),
model bawaan .env, atau nama preset Ultralytics: jalur sembarang dari browser tidak diterima.
"""
import importlib.util
import json
import os
import re
import tempfile
import threading

from django.conf import settings

PRESETS = ("yolo11n.pt", "yolo11s.pt", "yolov8n.pt", "yolov8s.pt")   # diunduh Ultralytics saat pertama dipakai (butuh internet)
EXTS = (".onnx", ".pt")
MAX_LISTED = 50
_DEVICE = re.compile(r"(cpu|\d+(,\d+)*)?")
_lock = threading.RLock()


class ModelSettingsError(ValueError):
    """Masukan tidak valid (pesan aman ditampilkan)."""


def _bounds():
    return {
        "conf": (0.05, 0.95), "nms_iou": (0.1, 0.9), "imgsz": (32, 1920), "fps": (0.5, 30.0),
    }


def defaults():
    """Nilai dari .env (tanpa penimpaan UI)."""
    d = settings.DETECTOR
    return {"model": d["model"], "conf": d["conf"], "nms_iou": d.get("nms_iou", 0.5), "imgsz": d["imgsz"],
            "fps": d["fps"], "device": d.get("device", "")}


def _read_overrides():
    try:
        with open(settings.MODEL_SETTINGS_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def models_dir():
    return settings.MODELS_DIR


def list_models():
    """Pilihan model: [{name, kind, note}] — berkas di models/, model bawaan .env, lalu preset."""
    items, seen = [], set()

    def add(name, kind, note=""):
        if name not in seen:
            seen.add(name)
            items.append({"name": name, "kind": kind, "note": note})

    try:
        names = sorted(n for n in os.listdir(models_dir()) if n.lower().endswith(EXTS) and os.path.isfile(os.path.join(models_dir(), n)))
    except OSError:
        names = []
    for n in names[:MAX_LISTED]:
        add(n, "file", "berkas di folder models/")
    env_model = settings.DETECTOR["model"]
    add(env_model, "env", "model bawaan .env")
    for n in PRESETS:
        add(n, "preset", "unduh otomatis (butuh internet)")
    return items


def resolve_model(name):
    """Nama pilihan -> nilai untuk cfg["model"] (jalur penuh bila berkas di models/)."""
    path = os.path.join(models_dir(), name)
    if os.path.sep not in name and "/" not in name and os.path.isfile(path):
        return path
    return name


def effective():
    """Konfigurasi deteksi yang berlaku: settings.DETECTOR + penimpaan UI (model sudah di-resolve ke jalur)."""
    cfg = dict(settings.DETECTOR)
    cfg.setdefault("nms_iou", 0.5)
    ov = _read_overrides()
    cfg.update({k: ov[k] for k in ("conf", "nms_iou", "imgsz", "fps", "device") if k in ov})
    name = ov.get("model") or settings.DETECTOR["model"]
    cfg["model_name"] = name
    cfg["model"] = resolve_model(name) if ov.get("model") else name
    return cfg


def current():
    """Pilihan yang tampil di UI (nama model, bukan jalur)."""
    cfg = effective()
    return {"model": cfg["model_name"], "conf": cfg["conf"], "nms_iou": cfg["nms_iou"], "imgsz": cfg["imgsz"],
            "fps": cfg["fps"], "device": cfg.get("device", "")}


def is_overridden():
    return bool(_read_overrides())


def validate(data):
    if not isinstance(data, dict):
        raise ModelSettingsError("Data tidak valid.")
    out = {}
    name = str(data.get("model") or "").strip()
    if name not in {m["name"] for m in list_models()}:
        raise ModelSettingsError("Model tidak ada dalam daftar. Taruh berkas .onnx/.pt di folder models/ lalu muat ulang.")
    out["model"] = name

    def number(key, label, cast):
        try:
            v = data[key]
            if isinstance(v, bool) or v is None or v == "":
                raise ValueError
            if cast is int:
                if float(v) != int(float(v)):
                    raise ValueError
                v = int(float(v))
            else:
                v = float(v)
        except (KeyError, ValueError, TypeError):
            raise ModelSettingsError(f"{label} harus berupa angka.") from None
        lo, hi = _bounds()[key]
        if not lo <= v <= hi:
            raise ModelSettingsError(f"{label} harus di antara {lo:g} dan {hi:g}.")
        return v

    out["conf"] = round(number("conf", "Skor minimum (conf)", float), 3)
    out["nms_iou"] = round(number("nms_iou", "NMS IoU", float), 3)
    out["imgsz"] = number("imgsz", "Ukuran masukan (imgsz)", int)
    if out["imgsz"] % 32:
        raise ModelSettingsError("Ukuran masukan (imgsz) harus kelipatan 32.")
    out["fps"] = round(number("fps", "Frame per detik deteksi", float), 2)
    device = str(data.get("device") or "").strip().lower()
    if not _DEVICE.fullmatch(device):
        raise ModelSettingsError('Device harus kosong (otomatis), "cpu", atau nomor GPU seperti "0".')
    out["device"] = device
    return out


def save(data):
    clean = validate(data)
    path = settings.MODEL_SETTINGS_FILE
    with _lock:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(clean, fh, indent=2)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    return clean


def reset():
    """Hapus penimpaan UI: kembali ke nilai .env."""
    with _lock:
        try:
            os.unlink(settings.MODEL_SETTINGS_FILE)
        except FileNotFoundError:
            pass


def runtimes():
    """Pustaka yang terpasang: menentukan jenis model yang bisa dijalankan."""
    return {"onnxruntime": importlib.util.find_spec("onnxruntime") is not None,
            "ultralytics": importlib.util.find_spec("ultralytics") is not None}
