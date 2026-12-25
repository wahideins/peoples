"""Penyimpanan hitungan harian per kamera (data/analytics/<id>.json): bertahan saat server dihidupkan ulang."""
import json
import os
import re
import tempfile

VERSION = 1
_CAM_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")


def path(directory, camera_id):
    if not _CAM_ID.fullmatch(str(camera_id)):
        raise ValueError("id kamera tidak valid")
    return os.path.join(directory, f"{camera_id}.json")


def load(directory, camera_id):
    """Kembalikan dict tersimpan, atau None bila tidak ada/rusak/versi lain (tidak pernah melempar)."""
    try:
        with open(path(directory, camera_id), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("version") == VERSION else None


def save(directory, camera_id, data):
    target = path(directory, camera_id)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"version": VERSION, **data}, fh)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def delete(directory, camera_id):
    try:
        os.unlink(path(directory, camera_id))
    except (OSError, ValueError):
        pass
