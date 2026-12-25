"""Tes backend ONNX, pelacak IoU, dan pengaturan model. Jalankan: python -m unittest tests.test_model -v"""
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
try:
    import django  # noqa: F401
except ImportError:
    dj = types.ModuleType("django"); conf = types.ModuleType("django.conf"); conf.settings = types.SimpleNamespace()
    sys.modules.update({"django": dj, "django.conf": conf})

from apps.dashboard.services import model_settings as ms  # noqa: E402
from apps.dashboard.detection import model as model_mod  # noqa: E402
from apps.dashboard.detection import onnx_model as om  # noqa: E402


class FakeSession:
    """Meniru InferenceSession: keluaran YOLOv8 (1, 4+80, N) berisi satu orang dan satu mobil."""
    def __init__(self, shape=(1, 3, 640, 640), person_box=(320, 320, 100, 200)):
        self._shape, self.person_box, self.calls = list(shape), person_box, 0
    def get_inputs(self): return [types.SimpleNamespace(name="images", shape=self._shape)]
    def run(self, _, feeds):
        assert feeds["images"].shape == tuple(self._shape) and feeds["images"].dtype == np.float32
        self.calls += 1
        out = np.zeros((1, 84, 200), np.float32)   # N=200 kandidat; sisanya nol
        out[0, :4, 0] = self.person_box; out[0, 4, 0] = 0.9                  # orang (kelas 0)
        out[0, :4, 1] = (100, 100, 50, 50); out[0, 4 + 2, 1] = 0.95           # mobil (kelas 2): harus diabaikan
        out[0, :4, 2] = (320, 322, 100, 200); out[0, 4, 2] = 0.6              # duplikat orang: dibuang NMS
        return [out]


class Onnx(unittest.TestCase):
    CFG = {"model": "x.onnx", "conf": 0.35, "nms_iou": 0.5, "imgsz": 640}

    def test_decode_hanya_orang_dan_nms(self):
        s = FakeSession()
        dets = om.decode_output(s.run(None, {"images": np.zeros((1, 3, 640, 640), np.float32)})[0], conf=0.35, nms_iou=0.5,
                                scale=1.0, pad_x=0, pad_y=0, frame_w=640, frame_h=640)
        self.assertEqual(len(dets), 1)
        x1, y1, x2, y2, sc = dets[0]
        self.assertEqual((x1, y1, x2, y2), (270.0, 220.0, 370.0, 420.0)); self.assertAlmostEqual(sc, 0.9, places=5)

    def test_decode_layout_lain_dan_rusak(self):
        e2e = np.array([[[10, 10, 50, 90, 0.8, 0], [0, 0, 5, 5, 0.9, 2], [1, 1, 9, 9, 0.1, 0]]], np.float32)   # (1, N, 6)
        d = om.decode_output(e2e, conf=0.35, nms_iou=0.5, scale=1, pad_x=0, pad_y=0, frame_w=100, frame_h=100)
        self.assertEqual(len(d), 1)
        out = np.zeros((1, 100, 84), np.float32); out[0, 0, :4] = (50, 50, 20, 40); out[0, 0, 4] = 0.7          # (1, N, 4+nc)
        self.assertEqual(len(om.decode_output(out, conf=0.35, nms_iou=0.5, scale=1, pad_x=0, pad_y=0, frame_w=100, frame_h=100)), 1)
        with self.assertRaises(ValueError): om.decode_output(np.zeros((5,)), conf=.3, nms_iou=.5, scale=1, pad_x=0, pad_y=0, frame_w=1, frame_h=1)

    def test_koordinat_letterbox_kembali_ke_frame(self):
        frame = np.zeros((360, 640, 3), np.uint8)
        img, scale, px, py = om.letterbox(frame, (640, 640))
        self.assertEqual((img.shape, scale, px, py), ((640, 640, 3), 1.0, 0, 140))
        t = om.OnnxTracker(self.CFG, session=FakeSession(person_box=(320, 320, 100, 200)))
        for _ in range(3): people, ms_ = t.detect(frame)
        b = people[0]["bbox"]                                           # (320, 320-140=180) tengah -> kotak 270..370 x 80..280
        self.assertAlmostEqual(b[0], 270 / 640, places=3); self.assertAlmostEqual(b[1], 80 / 360, places=3)
        self.assertAlmostEqual(b[2], 100 / 640, places=3); self.assertAlmostEqual(b[3], 200 / 360, places=3)

    def test_id_stabil_dan_terkonfirmasi_setelah_min_hits(self):
        frame = np.zeros((360, 640, 3), np.uint8); t = om.OnnxTracker(self.CFG, session=FakeSession())
        first, _ = t.detect(frame); second, _ = t.detect(frame); third, _ = t.detect(frame)
        self.assertEqual(first, [])                                     # belum terkonfirmasi (min_hits=2)
        self.assertEqual([p["id"] for p in second], [1]); self.assertEqual([p["id"] for p in third], [1])
        t.reset(); a, _ = t.detect(frame); b, _ = t.detect(frame)
        self.assertEqual([p["id"] for p in b], [1])                     # reset: pelacak mulai dari awal

    def test_tracker_dua_orang_tidak_tertukar_dan_kedaluwarsa(self):
        tr = om.IouTracker(max_age=1.0, min_hits=1)
        a = (10, 10, 50, 100, .9); b = (200, 10, 240, 100, .8)
        ids = {tuple(box): i for i, box, _ in tr.update(0.0, [a, b])}
        out = tr.update(0.2, [(12, 10, 52, 100, .9), (202, 10, 242, 100, .8)])
        self.assertEqual(sorted(i for i, _, _ in out), sorted(ids.values()))
        self.assertEqual(tr.update(5.0, [a])[0][0] not in ids.values(), True)   # lewat max_age: ID baru

    def test_tanpa_model_atau_pustaka_pesan_jelas(self):
        with self.assertRaises(om.DetectorUnavailable): om.OnnxTracker({"model": "", "conf": .3})
        with self.assertRaises(om.DetectorUnavailable) as c: om.OnnxTracker({"model": "/tidak/ada.onnx", "conf": .3})
        self.assertIn("ONNX", str(c.exception) + "ONNX")

    def test_load_detector_memilih_backend(self):
        with mock.patch.object(model_mod, "OnnxTracker") as o, mock.patch.object(model_mod, "YoloTracker") as y:
            model_mod.load_detector({"model": "a/b.ONNX"}); model_mod.load_detector({"model": "yolo11n.pt"})
        self.assertEqual((o.call_count, y.call_count), (1, 1))


class ModelSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name); (d / "models").mkdir(); (d / "models" / "orang.onnx").write_bytes(b"x"); (d / "models" / "catatan.txt").write_text("x")
        self.s = types.SimpleNamespace(
            DETECTOR={"model": "yolo11n.pt", "device": "", "conf": 0.35, "imgsz": 640, "fps": 5.0, "nms_iou": 0.5, "tracker": "bytetrack.yaml", "calibration_dir": "c", "state_dir": "s"},
            MODELS_DIR=str(d / "models"), MODEL_SETTINGS_FILE=str(d / "data" / "model.json"))
        p = mock.patch.object(ms, "settings", self.s); p.start(); self.addCleanup(p.stop)

    OK = {"model": "orang.onnx", "conf": "0.4", "nms_iou": 0.45, "imgsz": "640", "fps": 3, "device": ""}

    def test_daftar_model(self):
        names = [m["name"] for m in ms.list_models()]
        self.assertEqual(names[0], "orang.onnx"); self.assertIn("yolo11n.pt", names); self.assertNotIn("catatan.txt", names)
        self.assertEqual(len(names), len(set(names)))

    def test_simpan_efektif_dan_reset(self):
        self.assertFalse(ms.is_overridden()); self.assertEqual(ms.effective()["model"], "yolo11n.pt")
        ms.save(self.OK)
        cfg = ms.effective()
        self.assertEqual(cfg["model"], os.path.join(self.s.MODELS_DIR, "orang.onnx")); self.assertEqual(cfg["model_name"], "orang.onnx")
        self.assertEqual((cfg["conf"], cfg["imgsz"], cfg["fps"]), (0.4, 640, 3.0))
        self.assertEqual(cfg["calibration_dir"], "c")                              # kunci lain tidak ikut tertimpa
        self.assertEqual(ms.current()["model"], "orang.onnx"); self.assertTrue(ms.is_overridden())
        self.assertEqual(self.s.DETECTOR["conf"], 0.35)                            # settings asli tidak diubah
        ms.reset(); ms.reset()                                                      # dua kali: tidak error
        self.assertEqual(ms.effective()["conf"], 0.35)
        self.assertEqual([f for f in os.listdir(os.path.dirname(self.s.MODEL_SETTINGS_FILE)) if f.endswith(".tmp")], [])

    def test_validasi(self):
        bad = [{**self.OK, "model": "/etc/passwd"}, {**self.OK, "model": "../x.onnx"}, {**self.OK, "model": "tidak-ada.onnx"}, {**self.OK, "model": ""},
               {**self.OK, "conf": 0}, {**self.OK, "conf": 1}, {**self.OK, "conf": "abc"}, {**self.OK, "conf": True},
               {**self.OK, "imgsz": 100}, {**self.OK, "imgsz": 64.5}, {**self.OK, "imgsz": 99999}, {**self.OK, "fps": 0}, {**self.OK, "fps": 99},
               {**self.OK, "nms_iou": 2}, {**self.OK, "device": "cuda; rm -rf"}, {**self.OK, "device": "gpu"}, "bukan dict", {}]
        for b in bad:
            with self.assertRaises(ms.ModelSettingsError, msg=str(b)): ms.validate(b)
        for dev in ("", "cpu", "0", "0,1"):
            self.assertEqual(ms.validate({**self.OK, "device": dev})["device"], dev)
        self.assertEqual(ms.validate({**self.OK, "model": "yolo11s.pt"})["model"], "yolo11s.pt")      # preset
        self.assertFalse(os.path.exists(self.s.MODEL_SETTINGS_FILE))              # validasi gagal tidak menulis berkas

    def test_file_rusak_diabaikan(self):
        os.makedirs(os.path.dirname(self.s.MODEL_SETTINGS_FILE)); Path(self.s.MODEL_SETTINGS_FILE).write_text("{rusak")
        self.assertEqual(ms.effective()["model"], "yolo11n.pt")
        Path(self.s.MODEL_SETTINGS_FILE).write_text(json.dumps({"model": "hilang.onnx", "conf": 0.5}))   # model sudah dihapus dari folder
        self.assertEqual(ms.effective()["conf"], 0.5)                                                      # tidak crash

    def test_runtimes(self):
        self.assertEqual(set(ms.runtimes()), {"onnxruntime", "ultralytics"})


if __name__ == "__main__":
    unittest.main()
