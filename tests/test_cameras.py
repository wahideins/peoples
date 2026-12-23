"""Tes daftar kamera (tambah/ubah/hapus, kredensial). Jalankan: python -m unittest tests.test_cameras -v"""
import json
import os
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import django  # noqa: F401
except ImportError:
    dj = types.ModuleType("django"); conf = types.ModuleType("django.conf")
    conf.settings = types.SimpleNamespace()
    sys.modules.update({"django": dj, "django.conf": conf})

from dashboard import cameras  # noqa: E402

ENV_CAM = {"id": "cam1", "name": "Env", "mode": "demo", "url": "", "rtsp_url": "", "detect": False}


class Cameras(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "data", "cameras.json")
        self.s = types.SimpleNamespace(CAMERAS=[dict(ENV_CAM)], CAMERAS_FILE=self.file, DETECT_DEFAULT=False)
        p = mock.patch.object(cameras, "settings", self.s); p.start(); self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        cameras._cache.update(mtime=None, items=[])

    def test_tambah_rtsp_dengan_kredensial_diberi_encoding(self):
        c = cameras.create({"name": "Pintu Utama", "mode": "rtsp", "url": "rtsp://192.168.1.10:554/s1",
                            "username": "cctv", "password": "rah@sia:/?#", "detect": True})
        self.assertEqual(c["id"], "pintu-utama"); self.assertTrue(c["detect"])
        self.assertEqual(c["rtsp_url"], "rtsp://cctv:rah%40sia%3A%2F%3F%23@192.168.1.10:554/s1")
        pub = cameras.summary(c)
        self.assertEqual(pub["address"], "rtsp://192.168.1.10:554/s1"); self.assertTrue(pub["has_credentials"])
        self.assertNotIn("rah", json.dumps(pub)); self.assertNotIn("cctv", json.dumps(pub))
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)
        self.assertEqual([x["id"] for x in cameras.all_cameras()], ["cam1", "pintu-utama"])

    def test_id_unik_dan_tidak_menimpa_env(self):
        a = cameras.create({"name": "Cam", "mode": "demo"}); b = cameras.create({"name": "Cam", "mode": "demo"})
        self.assertEqual((a["id"], b["id"]), ("cam", "cam-2"))
        with self.assertRaises(cameras.CameraError): cameras.create({"id": "cam1", "name": "X", "mode": "demo"})
        with self.assertRaises(cameras.CameraError): cameras.create({"id": "../x", "name": "X", "mode": "demo"})

    def test_validasi(self):
        bad = [
            {"name": "", "mode": "demo"}, {"name": "a", "mode": "ftp"},
            {"name": "a", "mode": "rtsp", "url": "http://x/y"}, {"name": "a", "mode": "rtsp", "url": "rtsp://"},
            {"name": "a", "mode": "rtsp", "url": "rtsp://h:99999/x"}, {"name": "a", "mode": "rtsp", "url": "rtsp://h/x y"},
            {"name": "a", "mode": "mjpeg", "url": "rtsp://h/x"}, {"name": "a", "mode": "mjpeg", "url": "http://u:p@h/x"},
            {"name": "a", "mode": "hls", "url": "/etc/passwd"}, {"name": "a", "mode": "mjpeg", "url": "http://h/x", "detect": True},
            "bukan dict",
        ]
        for b in bad:
            with self.assertRaises(cameras.CameraError, msg=str(b)): cameras.build(b)
        self.assertEqual(cameras.build({"name": "h", "mode": "hls", "url": "/hls/a/index.m3u8"})["url"], "/hls/a/index.m3u8")

    def test_ubah_pertahankan_url_dan_password(self):
        c = cameras.create({"name": "A", "mode": "rtsp", "url": "rtsp://h/s", "username": "u", "password": "p@1"})
        n = cameras.update(c["id"], {"name": "B", "mode": "rtsp", "url": "", "detect": True})          # login & URL tetap
        self.assertEqual((n["name"], n["rtsp_url"], n["detect"]), ("B", c["rtsp_url"], True))
        n = cameras.update(c["id"], {"name": "B", "mode": "rtsp", "url": "", "username": "u", "password": ""})
        self.assertEqual(n["rtsp_url"], c["rtsp_url"])                                                   # username sama: sandi lama
        n = cameras.update(c["id"], {"name": "B", "mode": "rtsp", "url": "rtsp://h2/s", "username": "x", "password": "y"})
        self.assertEqual(n["rtsp_url"], "rtsp://x:y@h2/s")
        with self.assertRaises(KeyError): cameras.update("tidak-ada", {"name": "a", "mode": "demo"})

    def test_hapus_dan_file_rusak(self):
        c = cameras.create({"name": "A", "mode": "demo"})
        cameras.delete(c["id"]); self.assertEqual([x["id"] for x in cameras.all_cameras()], ["cam1"])
        with self.assertRaises(KeyError): cameras.delete(c["id"])
        Path(self.file).write_text("{rusak"); cameras._cache["mtime"] = None
        self.assertEqual([x["id"] for x in cameras.all_cameras()], ["cam1"])                             # tidak crash
        self.assertEqual([f for f in os.listdir(os.path.dirname(self.file)) if f.endswith(".tmp")], [])

    def test_scrub_dan_mask(self):
        cam = {"rtsp_url": "rtsp://u:s%40cret@h/x"}
        self.assertNotIn("s%40cret", cameras.scrub("gagal rtsp://u:s%40cret@h/x", cam))
        self.assertNotIn("s@cret", cameras.scrub("auth s@cret salah", cam))
        self.assertEqual(cameras.mask_url("rtsp://u:p@h:554/x"), "rtsp://h:554/x")


if __name__ == "__main__":
    unittest.main()
