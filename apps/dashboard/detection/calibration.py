"""Berkas kalibrasi garis hitung & zona: <calibration_dir>/<id-kamera>.json

{
  "line":  {"p1": [0.1, 0.9], "p2": [0.6, 0.9], "inside": [0.35, 0.6], "label": "Pintu"},
  "zones": [{"id": "z1", "name": "Kasir", "min_dwell_s": 3, "polygon": [[0.1,0.1],[0.4,0.1],[0.4,0.4],[0.1,0.4]]}]
}
"inside" = satu titik di sisi DALAM toko; melintas garis ke arah sana dihitung "in".
Koordinat 0-1 relatif ke frame (kiri-atas = 0,0). Keduanya opsional.
"staff": true (opsional) = zona khusus staf: orang yang masuk zona ini otomatis dianggap Staff selama masih terlacak,
tidak dihitung sebagai pengunjung (masuk/keluar, dwell).
"min_dwell_s" (opsional, default 3): orang yang berada di zona kurang dari ini tidak dihitung sebagai kunjungan
(menyaring orang yang hanya lewat). Bila zona saling tumpang tindih, zona yang lebih dulu di daftar yang dipakai.
"""
import json
import os
import re
import tempfile
import time
from pathlib import Path

DEFAULT_MIN_DWELL = 3.0
MAX_ZONES = 30
MAX_VERTICES = 60
MAX_MIN_DWELL = 3600.0
_CAM_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


class CalibrationError(ValueError):
    pass


def _pt(v, where):
    try:
        x, y = float(v[0]), float(v[1])
    except (TypeError, ValueError, IndexError, KeyError):
        raise CalibrationError(f"{where}: titik harus [x, y]") from None
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise CalibrationError(f"{where}: koordinat harus di antara 0 dan 1")
    return [round(x, 4), round(y, 4)]


def validate(data):
    """Kembalikan dict {line, zones} yang sudah dibersihkan, atau raise CalibrationError."""
    if not isinstance(data, dict):
        raise CalibrationError("isi berkas harus objek JSON")
    out = {"line": None, "zones": []}
    line = data.get("line")
    if line:
        p1, p2, ins = _pt(line.get("p1"), "line.p1"), _pt(line.get("p2"), "line.p2"), _pt(line.get("inside"), "line.inside")
        if p1 == p2:
            raise CalibrationError("line: p1 dan p2 tidak boleh sama")
        from .geometry import signed_side
        if signed_side(ins, p1, p2) == 0:
            raise CalibrationError("line.inside tidak boleh tepat di atas garis")
        out["line"] = {"p1": p1, "p2": p2, "inside": ins, "label": str(line.get("label") or "Garis hitung")}
    ids = set()
    zones = data.get("zones") or []
    if not isinstance(zones, list):
        raise CalibrationError("zones harus berupa daftar")
    if len(zones) > MAX_ZONES:
        raise CalibrationError(f"zona maksimal {MAX_ZONES}")
    for i, z in enumerate(zones):
        if not isinstance(z, dict):
            raise CalibrationError(f"zones[{i}]: harus objek")
        raw = z.get("polygon") or []
        if not isinstance(raw, list) or len(raw) > MAX_VERTICES:
            raise CalibrationError(f"zones[{i}]: polygon maksimal {MAX_VERTICES} titik")
        poly = [_pt(p, f"zones[{i}].polygon") for p in raw]
        if len(poly) < 3:
            raise CalibrationError(f"zones[{i}]: polygon minimal 3 titik")
        zid = str(z.get("id") or f"z{i + 1}")
        if not _CAM_ID.match(zid):
            raise CalibrationError(f"zones[{i}]: id hanya boleh huruf, angka, _ dan -")
        if zid in ids:
            raise CalibrationError(f"zones[{i}]: id {zid!r} dobel")
        ids.add(zid)
        name = str(z.get("name") or zid).strip()[:60] or zid
        try:
            md = float(z.get("min_dwell_s", DEFAULT_MIN_DWELL))
        except (TypeError, ValueError):
            raise CalibrationError(f"zones[{i}]: min_dwell_s harus angka") from None
        if not 0 <= md <= MAX_MIN_DWELL:
            raise CalibrationError(f"zones[{i}]: min_dwell_s harus 0-{int(MAX_MIN_DWELL)} detik")
        zone = {"id": zid, "name": name, "min_dwell_s": round(md, 1), "polygon": poly}
        if z.get("staff") is True:
            zone["staff"] = True
        out["zones"].append(zone)
    if out["line"]:
        out["line"]["label"] = out["line"]["label"].strip()[:60] or "Garis hitung"
    return out


def calibration_path(directory, camera_id):
    if not _CAM_ID.match(str(camera_id)):
        raise CalibrationError("id kamera tidak valid")
    return Path(directory) / f"{camera_id}.json"


def load(directory, camera_id):
    """Baca berkas kalibrasi satu kamera. Berkas tak ada -> kosong. Rusak -> CalibrationError."""
    path = calibration_path(directory, camera_id)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {"line": None, "zones": []}
    try:
        return validate(json.loads(text))
    except json.JSONDecodeError as exc:
        raise CalibrationError(f"{path.name}: JSON rusak ({exc.msg})") from exc


def save(directory, camera_id, data):
    """Validasi lalu tulis atomik (berkas sementara + replace) agar pembaca tak pernah melihat berkas setengah jadi."""
    value = validate(data)
    path = calibration_path(directory, camera_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(value, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return value


class CalibrationStore:
    """Membaca berkas kalibrasi satu kamera dan memuat ulang otomatis bila berubah."""

    def __init__(self, directory, camera_id, recheck=2.0):
        self.path = Path(directory) / f"{camera_id}.json"
        self.recheck = recheck
        self.value = {"line": None, "zones": []}
        self.error = None
        self._mtime = None
        self._checked = 0.0

    def get(self, now=None):
        now = time.time() if now is None else now
        if now - self._checked < self.recheck:
            return self.value
        self._checked = now
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            if self._mtime is not None:
                self.value, self._mtime = {"line": None, "zones": []}, None
            self.error = None
            return self.value
        if mtime == self._mtime:
            return self.value
        self._mtime = mtime
        try:
            self.value = validate(json.loads(self.path.read_text(encoding="utf-8-sig")))
            self.error = None
        except (OSError, json.JSONDecodeError, CalibrationError) as exc:
            self.error = f"{self.path.name}: {exc}"  # nilai lama tetap dipakai
        return self.value
