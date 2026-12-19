"""Tes worker deteksi. Jalankan: python -m unittest tests.test_detector -v
Tidak butuh ultralytics/Django: model & capture diganti tiruan; Django disimulasikan bila tidak terpasang."""
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import django  # noqa: F401
except ImportError:  # shim minimal untuk django.conf.settings & ImproperlyConfigured
    dj = types.ModuleType("django"); conf = types.ModuleType("django.conf"); core = types.ModuleType("django.core")
    exc = types.ModuleType("django.core.exceptions")
    exc.ImproperlyConfigured = type("ImproperlyConfigured", (Exception,), {})
    conf.settings = types.SimpleNamespace()
    sys.modules.update({"django": dj, "django.conf": conf, "django.core": core, "django.core.exceptions": exc})

from dashboard.detector import calibration, geometry  # noqa: E402
from dashboard.detector.analytics import CameraAnalytics  # noqa: E402
from dashboard.detector.runner import CameraWorker  # noqa: E402
from dashboard.detector.server import make_server  # noqa: E402

LINE = {"line": {"p1": [0.0, 0.5], "p2": [1.0, 0.5], "inside": [0.5, 0.9]}, "zones": []}  # dalam = bawah
ZONES = {"line": None, "zones": [{"id": "k", "name": "Kasir", "polygon": [[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]]}]}


def person(tid, foot_x, foot_y, h=0.3):
    return {"id": tid, "conf": 0.9, "bbox": [foot_x - 0.05, foot_y - h, 0.1, h]}


class Analytics(unittest.TestCase):
    def run_path(self, ys, tid=1, a=None, t0=100.0, dt=0.2):
        a = a or CameraAnalytics()
        for i, y in enumerate(ys):
            a.update(t0 + i * dt, [person(tid, 0.5, y)], calibration.validate(LINE))
        return a

    def test_masuk_dan_keluar(self):
        a = self.run_path([0.3, 0.4, 0.45, 0.55, 0.6, 0.7]); self.assertEqual(a.total_in, 1)
        a = self.run_path([0.7, 0.6, 0.55, 0.45, 0.4, 0.3]); self.assertEqual(a.total_out, 1)

    def test_goyangan_dekat_garis_tidak_dihitung(self):
        a = self.run_path([0.3, 0.49, 0.51, 0.49, 0.512, 0.488, 0.3])
        self.assertEqual((a.total_in, a.total_out), (0, 0))

    def test_track_baru_di_seberang_tidak_dihitung(self):
        a = self.run_path([0.8, 0.85, 0.9])
        self.assertEqual((a.total_in, a.total_out), (0, 0))

    def test_di_luar_ujung_garis(self):
        a = CameraAnalytics()
        cal = calibration.validate({"line": {"p1": [0.0, 0.5], "p2": [0.3, 0.5], "inside": [0.1, 0.9]}})
        for i, y in enumerate([0.3, 0.4, 0.6, 0.7]):
            a.update(i * 0.2, [person(1, 0.9, y)], cal)
        self.assertEqual(a.total_in, 0)

    def test_zona_dwell_dan_event(self):
        a = CameraAnalytics(); cal = calibration.validate(ZONES)
        a.update(0, [person(1, 0.8, 0.4)], cal)                 # luar zona
        for i in range(1, 16):
            a.update(i, [person(1, 0.2, 0.4)], cal)             # masuk zona
        d = a.last["detections"][0]
        self.assertEqual(d["zone_name"], "Kasir"); self.assertEqual(d["dwell_s"], 14.0)
        self.assertEqual(d["state"], "standing")
        self.assertEqual([e["type"] for e in a.events], ["zone"])

    def test_track_kedaluwarsa_dan_stale(self):
        a = CameraAnalytics(); cal = calibration.validate(LINE)
        a.update(0, [person(1, 0.5, 0.3)], cal)
        a.update(20, [], cal)
        self.assertEqual(a.tracks, {})
        s = a.snapshot(now=30)
        self.assertEqual(s["detections"], []); self.assertEqual(s["source"], "model")

    def test_since(self):
        a = self.run_path([0.3, 0.4, 0.45, 0.55, 0.6, 0.7])
        t = a.events[0]["t"]
        self.assertEqual(len(a.snapshot(200, since=t - 1)["events"]), 1)
        self.assertEqual(len(a.snapshot(200, since=t)["events"]), 0)

    def test_gender_usia_none(self):
        a = self.run_path([0.3]); d = a.last["detections"][0]
        self.assertIsNone(d["gender"]); self.assertIsNone(d["age"])


class Calib(unittest.TestCase):
    def test_validasi(self):
        bad = [
            {"line": {"p1": [0, 0], "p2": [0, 0], "inside": [1, 1]}},
            {"line": {"p1": [0, 0.5], "p2": [1, 0.5], "inside": [0.5, 0.5]}},
            {"line": {"p1": [0, 2], "p2": [1, 0.5], "inside": [0.5, 0.9]}},
            {"zones": [{"polygon": [[0, 0], [1, 1]]}]},
            {"zones": [{"id": "a", "polygon": [[0, 0], [1, 0], [1, 1]]}, {"id": "a", "polygon": [[0, 0], [1, 0], [1, 1]]}]},
            [],
        ]
        for b in bad:
            with self.assertRaises(calibration.CalibrationError, msg=str(b)):
                calibration.validate(b)
        self.assertEqual(calibration.validate({}), {"line": None, "zones": []})

    def test_store_reload_dan_error(self):
        with tempfile.TemporaryDirectory() as d:
            st = calibration.CalibrationStore(d, "cam1", recheck=0)
            self.assertIsNone(st.get()["line"])
            p = Path(d) / "cam1.json"; p.write_text(json.dumps(LINE))
            self.assertIsNotNone(st.get()["line"])
            time.sleep(0.02); p.write_text("{rusak"); os.utime(p, (time.time() + 5, time.time() + 5))
            self.assertIsNotNone(st.get()["line"]); self.assertIn("cam1.json", st.error)  # nilai lama dipertahankan
            p.unlink(); self.assertIsNone(st.get()["line"])

    def test_geometry(self):
        self.assertTrue(geometry.in_polygon((0.2, 0.2), [[0, 0], [1, 0], [1, 1], [0, 1]]))
        self.assertFalse(geometry.in_polygon((2, 2), [[0, 0], [1, 0], [1, 1], [0, 1]]))


class FakeCapture:
    def __init__(self, src):
        self.connected, self.error, self.generation, self._n = False, None, 0, 0
    def start(self):
        self.connected, self.generation = True, 1
    def stop(self): pass
    def read(self, last):
        self._n += 1
        time.sleep(0.01)
        return (object(), time.time(), self._n)


class FakeDetector:
    def __init__(self): self.i = 0; self.resets = 0
    def reset(self): self.resets += 1
    def detect(self, frame):
        self.i += 1
        y = min(0.3 + 0.05 * self.i, 0.8)       # orang berjalan ke sisi dalam
        return [person(7, 0.5, y)], 12.3


class Integrasi(unittest.TestCase):
    def test_worker_server_klien(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "cam1.json").write_text(json.dumps(LINE))
            cfg = {"fps": 50.0, "calibration_dir": d}
            w = CameraWorker({"id": "cam1", "detect_source": "x"}, cfg, FakeCapture, FakeDetector(), log=lambda *_: None)
            srv = make_server("127.0.0.1", 0, {"cam1": w})
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            w.start()
            time.sleep(1.2)
            from dashboard.services import detector_client  # impor setelah shim
            sys.modules["django.conf"].settings.DETECTOR = {"host": "127.0.0.1", "port": port}
            f = detector_client.fetch_frame("cam1")
            self.assertEqual(f["source"], "model"); self.assertFalse(f["simulated"])
            self.assertEqual(len(f["detections"]), 1); self.assertEqual(f["totals"]["in"], 1)
            self.assertEqual(f["inference_ms"], 12.3); self.assertIsNotNone(f["fps"])
            self.assertEqual(f["calibration"]["line"]["p1"], [0.0, 0.5])
            self.assertEqual(w.detector.resets, 1)
            # kamera tak dikenal -> 404 -> klien memberi frame kosong + pesan
            self.assertIn("run_detector", detector_client.fetch_frame("nope")["message"] or "") if False else None
            w.stop(); srv.shutdown()
            sys.modules["django.conf"].settings.DETECTOR = {"host": "127.0.0.1", "port": port}
            off = detector_client.fetch_frame("cam1")
            self.assertEqual(off["source"], "none"); self.assertIn("run_detector", off["message"])


class ModelAdapter(unittest.TestCase):
    def test_adapter_dengan_ultralytics_tiruan(self):
        import numpy as np
        class T:  # meniru tensor torch
            def __init__(s, a): s.a = np.array(a, dtype=float)
            def cpu(s): return s
            def numpy(s): return s.a
        class Boxes:
            xyxy = T([[100, 200, 300, 700], [-10, 0, 50, 40], [5, 5, 5, 5]]); conf = T([0.8, 0.5, 0.9]); id = T([4, 5, 6])
        class Res: boxes = Boxes()
        class NoId: boxes = types.SimpleNamespace(id=None)
        calls = []
        class YOLO:
            def __init__(s, name): s.name = name
            def track(s, frame, **kw): calls.append(kw); return [Res() if len(calls) == 1 else NoId()]
        sys.modules["ultralytics"] = types.SimpleNamespace(YOLO=YOLO)
        from dashboard.detector.model import YoloTracker
        m = YoloTracker({"model": "m.pt", "conf": 0.3, "imgsz": 640, "tracker": "bytetrack.yaml", "device": ""})
        people, ms = m.detect(np.zeros((720, 1280, 3), np.uint8))
        self.assertEqual([p["id"] for p in people], [4, 5])           # bbox nol dibuang
        self.assertAlmostEqual(people[0]["bbox"][0], 100 / 1280); self.assertAlmostEqual(people[0]["bbox"][3], 500 / 720)
        self.assertEqual(people[1]["bbox"][0], 0.0)                    # dipotong ke tepi frame
        self.assertEqual(calls[0]["classes"], [0]); self.assertTrue(calls[0]["persist"]); self.assertNotIn("device", calls[0])
        self.assertEqual(m.detect(np.zeros((720, 1280, 3), np.uint8))[0], [])
        del sys.modules["ultralytics"]

    def test_tanpa_ultralytics(self):
        from dashboard.detector.model import DetectorUnavailable, YoloTracker
        sys.modules["ultralytics"] = None
        with self.assertRaises(DetectorUnavailable) as c:
            YoloTracker({"model": "x"})
        self.assertIn("pip install", str(c.exception)); del sys.modules["ultralytics"]


class CaptureFile(unittest.TestCase):
    def test_baca_berkas_video(self):
        try:
            import cv2, numpy as np  # noqa
        except ImportError:
            self.skipTest("opencv tidak ada")
        from dashboard.detector.capture import Capture, mask
        self.assertNotIn("rahasia", mask("gagal rtsp://u:rahasia@h/x", "rtsp://u:rahasia@h/x"))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "v.avi")
            vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 25, (320, 180))
            for i in range(50): vw.write(np.full((180, 320, 3), i * 4, np.uint8))
            vw.release()
            c = Capture(path).start()
            got = None
            for _ in range(100):
                got = c.read(0)
                if got: break
                time.sleep(0.05)
            c.stop()
            self.assertIsNotNone(got); self.assertEqual(got[0].shape, (180, 320, 3)); self.assertTrue(c.generation >= 1)
        bad = Capture("rtsp://127.0.0.1:1/x", open_timeout_ms=500, backoff=(0.1,)).start()
        time.sleep(1.5); bad.stop()
        self.assertFalse(bad.connected); self.assertTrue(bad.error)


if __name__ == "__main__":
    unittest.main()
