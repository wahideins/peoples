"""Berkas kalibrasi garis hitung & zona: <calibration_dir>/<id-kamera>.json

{
  "line":  {"p1": [0.1, 0.9], "p2": [0.6, 0.9], "inside": [0.35, 0.6], "label": "Pintu"},
  "zones": [{"id": "z1", "name": "Kasir", "polygon": [[0.1,0.1],[0.4,0.1],[0.4,0.4],[0.1,0.4]]}]
}
"inside" = satu titik di sisi DALAM toko; melintas garis ke arah sana dihitung "in".
Koordinat 0-1 relatif ke frame (kiri-atas = 0,0). Keduanya opsional.
"""
import json
import time
from pathlib import Path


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
    for i, z in enumerate(data.get("zones") or []):
        poly = [_pt(p, f"zones[{i}].polygon") for p in (z.get("polygon") or [])]
        if len(poly) < 3:
            raise CalibrationError(f"zones[{i}]: polygon minimal 3 titik")
        zid = str(z.get("id") or f"z{i + 1}")
        if zid in ids:
            raise CalibrationError(f"zones[{i}]: id {zid!r} dobel")
        ids.add(zid)
        out["zones"].append({"id": zid, "name": str(z.get("name") or zid), "polygon": poly})
    return out


def save(directory, camera_id, data):
    """Validasi lalu tulis berkas kalibrasi secara atomik. Kembalikan data yang tersimpan."""
    clean = validate(data)
    path = Path(directory) / f"{camera_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return clean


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
