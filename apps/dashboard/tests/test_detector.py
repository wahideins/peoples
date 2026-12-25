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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

try:
    import django  # noqa: F401
except ImportError:  # shim minimal untuk django.conf.settings & ImproperlyConfigured
    dj = types.ModuleType("django"); conf = types.ModuleType("django.conf"); core = types.ModuleType("django.core")
    exc = types.ModuleType("django.core.exceptions")
    exc.ImproperlyConfigured = type("ImproperlyConfigured", (Exception,), {})
    conf.settings = types.SimpleNamespace()
    sys.modules.update({"django": dj, "django.conf": conf, "django.core": core, "django.core.exceptions": exc})

from apps.dashboard.detection import calibration, geometry  # noqa: E402
from apps.dashboard.detection.analytics import CameraAnalytics  # noqa: E402
from apps.dashboard.detection import pipeline as pl  # noqa: E402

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


class FakeDetector:
    """Orang berjalan ke sisi dalam: kaki di y = 0.3 + 0.05*i (garis di y=0.5, dalam = bawah)."""
    def __init__(self): self.i = 0; self.resets = 0
    def reset(self): self.resets += 1
    def detect(self, frame):
        self.i += 1
        return [person(7, 0.5, min(0.3 + 0.05 * self.i, 0.8))], 12.3


def wait_for(cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond(): return True
        time.sleep(0.02)
    return False


class Pipeline(unittest.TestCase):
    def make(self, factory=None, fps=100.0):
        d = tempfile.mkdtemp(); (Path(d) / "cam1.json").write_text(json.dumps(LINE))
        return pl.DetectionPipeline("cam1", factory or (lambda cfg: FakeDetector()), {"fps": fps, "calibration_dir": d})

    def feed(self, p, n, frame=None):
        import numpy as np
        frame = frame if frame is not None else np.zeros((180, 320, 3), np.uint8)
        for _ in range(n):
            p.submit(frame); time.sleep(0.03)

    def test_alur_submit_hitung_frame_dan_anotasi(self):
        import numpy as np
        p = self.make(); p.start()
        self.assertTrue(wait_for(lambda: p.status().state == pl.RUNNING))
        self.feed(p, 12)
        f = p.frame()
        self.assertEqual(f["source"], "model"); self.assertFalse(f["simulated"])
        self.assertEqual(f["totals"]["in"], 1); self.assertEqual(f["inference_ms"], 12.3)
        self.assertEqual(f["calibration"]["line"]["p1"], [0.0, 0.5]); self.assertEqual(len(f["detections"]), 1)
        img = np.zeros((360, 640, 3), np.uint8); p.annotate(img)
        self.assertGreater(int((img.sum(axis=2) > 0).sum()), 500)       # kotak, garis, dan label tergambar
        p.stop(); self.assertEqual(p.status().state, pl.STOPPED)

    def test_frame_dibuang_bila_sibuk(self):
        import numpy as np
        gate = threading.Event(); seen = []
        class Slow(FakeDetector):
            def detect(s, frame): seen.append(1); gate.wait(2); return [], 1.0
        p = self.make(lambda cfg: Slow()); p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
        fr = np.zeros((90, 160, 3), np.uint8)
        for _ in range(20): p.submit(fr); time.sleep(0.01)
        gate.set(); time.sleep(0.2); p.stop()
        self.assertLessEqual(len(seen), 2)                               # antrean tidak menumpuk

    def test_batas_fps_penerimaan(self):
        import numpy as np
        p = self.make(fps=2.0); p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
        fr = np.zeros((90, 160, 3), np.uint8)
        for _ in range(30): p.submit(fr); time.sleep(0.02)               # 0,6 dtk => paling banyak ~2 frame
        time.sleep(0.2); p.stop()
        self.assertLessEqual(p.analytics.fps or 0, 3)

    def test_model_tidak_tersedia(self):
        from apps.dashboard.detection.model import DetectorUnavailable
        def boom(cfg): raise DetectorUnavailable("Paket 'ultralytics' belum terpasang.")
        p = self.make(boom); p.start()
        self.assertTrue(wait_for(lambda: p.status().state == pl.UNAVAILABLE))
        self.assertIn("ultralytics", p.frame()["message"]); self.assertFalse(p.active)
        import numpy as np
        p.submit(np.zeros((9, 9, 3), np.uint8)); p.annotate(np.zeros((9, 9, 3), np.uint8))   # tidak melempar

    def test_reset_tracker_setelah_jeda(self):
        import numpy as np
        det = FakeDetector(); clock = [1000.0]
        d = tempfile.mkdtemp()
        p = pl.DetectionPipeline("c", lambda cfg: det, {"fps": 100.0, "calibration_dir": d}, clock=lambda: clock[0])
        p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
        fr = np.zeros((9, 9, 3), np.uint8)
        p.submit(fr); time.sleep(0.1); clock[0] += 30; time.sleep(0.02); p.submit(fr); time.sleep(0.2); p.stop()
        self.assertEqual(det.resets, 1)

    def test_kalibrasi_rusak_diberitahukan(self):
        p = self.make(); p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
        self.feed(p, 3); self.assertIsNotNone(p.calib.get()["line"])     # kalibrasi yang baik terbaca dulu
        path = Path(p.calib.path); path.write_text("{rusak"); os.utime(path, (time.time() + 9, time.time() + 9))
        p.calib._checked = 0; self.feed(p, 6)
        self.assertIn("tidak valid", p.frame()["message"] or ""); self.assertIsNotNone(p.frame()["calibration"]["line"]); p.stop()



class Persist2(unittest.TestCase):
    def make(self, state_dir, clock=None):
        d = tempfile.mkdtemp(); (Path(d) / "cam1.json").write_text(json.dumps({**LINE, "zones": ZK["zones"]}))
        kw = {"clock": clock} if clock else {}
        return pl.DetectionPipeline("cam1", lambda cfg: FakeDetector(), {"fps": 100.0, "calibration_dir": d, "state_dir": state_dir}, **kw)

    def feed(self, p, n):
        import numpy as np
        for _ in range(n): p.submit(np.zeros((9, 9, 3), np.uint8)); time.sleep(0.03)

    def test_hitungan_dipulihkan_setelah_restart(self):
        with tempfile.TemporaryDirectory() as sd:
            p = self.make(sd); p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
            self.feed(p, 12); self.assertEqual(p.frame()["totals"]["in"], 1); p.stop()
            self.assertTrue(os.path.exists(os.path.join(sd, "cam1.json")))
            q = self.make(sd); q.start(); wait_for(lambda: q.status().state == pl.RUNNING); time.sleep(0.1)
            self.assertEqual(q.frame()["totals"]["in"], 1); q.stop()

    def test_hari_berbeda_tidak_dipulihkan_dan_pergantian_hari_mereset(self):
        from apps.dashboard.detection import state
        with tempfile.TemporaryDirectory() as sd:
            state.save(sd, "cam1", {"day": "2001-01-01", "total_in": 99, "total_out": 5, "zones": {}})
            clock = [1_800_000_000.0]
            p = self.make(sd, clock=lambda: clock[0]); p.start(); wait_for(lambda: p.status().state == pl.RUNNING)
            self.assertEqual(p.frame()["totals"]["in"], 0)                     # data hari lain diabaikan
            self.feed(p, 12); self.assertEqual(p.frame()["totals"]["in"], 1)
            clock[0] += 86400 * 2; self.feed(p, 2)
            self.assertEqual(p.frame()["totals"]["in"], 0); p.stop()           # ganti hari: mulai dari nol

    def test_model_gagal_tidak_menimpa_data_lama(self):
        from apps.dashboard.detection import state
        from apps.dashboard.detection.model import DetectorUnavailable
        with tempfile.TemporaryDirectory() as sd:
            day = time.strftime("%Y-%m-%d")
            state.save(sd, "cam1", {"day": day, "total_in": 7, "total_out": 0, "zones": {}})
            def boom(cfg): raise DetectorUnavailable("x")
            d = tempfile.mkdtemp()
            p = pl.DetectionPipeline("cam1", boom, {"fps": 5.0, "calibration_dir": d, "state_dir": sd}); p.start()
            wait_for(lambda: p.status().state == pl.UNAVAILABLE); p.stop()
            self.assertEqual(state.load(sd, "cam1")["total_in"], 7)

    def test_state_tahan_data_rusak(self):
        from apps.dashboard.detection import state
        a = CameraAnalytics()
        a.load_state({"total_in": "x", "total_out": -3, "zones": {"k": {"visits": "?", "durations": ["a", 4, None], "recent": [1, {"id": 2}]}, "z": 5}})
        self.assertEqual((a.total_in, a.total_out), (0, 0)); self.assertEqual(list(a.agg["k"].durations), [4.0])
        with tempfile.TemporaryDirectory() as sd:
            Path(sd, "cam1.json").write_text("{rusak"); self.assertIsNone(state.load(sd, "cam1"))
            self.assertIsNone(state.load(sd, "tidak-ada"))
            with self.assertRaises(ValueError): state.save(sd, "../x", {})
            state.delete(sd, "cam1"); self.assertFalse(Path(sd, "cam1.json").exists())

    def test_dwell_ikut_dipulihkan(self):
        a = CameraAnalytics(); cal = calibration.validate(ZK)
        t = 0.0
        for x in (0.2,) * 10 + (0.8,): a.update(t, [person(1, x, 0.4)], cal); t += 1.0
        b = CameraAnalytics(); b.load_state(json.loads(json.dumps(a.export_state())))
        sa, sb = a.zone_stats(cal["zones"])[0], b.zone_stats(cal["zones"])[0]
        self.assertEqual((sb["visits"], sb["median_s"], sb["max_s"]), (sa["visits"], sa["median_s"], sa["max_s"]))
        self.assertEqual(sb["visits"], 1)


class Streaming(unittest.TestCase):
    def video(self, d, n=600):
        import cv2, numpy as np
        path = os.path.join(d, "v.avi")
        vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 25, (320, 180))
        for i in range(n): vw.write(np.full((180, 320, 3), i * 3 % 255, np.uint8))
        vw.release(); return path

    def test_reader_mjpeg_dan_status(self):
        try: import cv2  # noqa
        except ImportError: self.skipTest("opencv tidak ada")
        from apps.dashboard.streaming import mjpeg
        from apps.dashboard.streaming.config import StreamConfig
        from apps.dashboard.streaming.reader import RtspReader, LIVE
        with tempfile.TemporaryDirectory() as d:
            got = []; ann = []
            r = RtspReader("c", self.video(d), StreamConfig(max_fps=50.0), on_frame=lambda f: got.append(f.shape), annotate=lambda f: ann.append(1))
            r.start()
            self.assertTrue(wait_for(lambda: r.status().state == LIVE and r.latest_jpeg()))
            self.assertEqual(r.status().width, 320); self.assertTrue(got and ann)
            it = mjpeg.mjpeg_stream(r); part = next(it)
            self.assertIn(b"Content-Type: image/jpeg", part); self.assertTrue(part.endswith(b"\r\n"))
            self.assertEqual(r.idle_seconds(), 0.0)           # sedang ada penonton
            it.close(); r.stop()

    def test_manager_keep_alive_dan_idle(self):
        try: import cv2  # noqa
        except ImportError: self.skipTest("opencv tidak ada")
        from apps.dashboard.streaming.config import StreamConfig
        from apps.dashboard.streaming.manager import StreamManager
        with tempfile.TemporaryDirectory() as d:
            m = StreamManager(StreamConfig(idle_stop_seconds=0.1), reap_interval=60)
            v = self.video(d)
            m.ensure("a", v, keep_alive=True); m.ensure("b", v)
            time.sleep(0.4)
            self.assertEqual(m.reap_idle(), ["b"])             # tanpa penonton: berhenti, kecuali yang keep_alive
            self.assertIsNotNone(m.get("a")); m.shutdown()

    def test_rtsp_gagal_ada_status_error_tanpa_url(self):
        try: import cv2  # noqa
        except ImportError: self.skipTest("opencv tidak ada")
        from apps.dashboard.streaming.config import StreamConfig
        from apps.dashboard.streaming.reader import RtspReader, ERROR
        r = RtspReader("c", "rtsp://user:rahasia@127.0.0.1:1/x", StreamConfig(open_timeout_ms=500, retry_min=0.1))
        r.start()
        self.assertTrue(wait_for(lambda: r.status().state == ERROR, 10))
        self.assertNotIn("rahasia", r.status().message); self.assertNotIn("127.0.0.1", r.status().message); r.stop()

    def test_runtime_video_ke_deteksi_ke_gambar(self):
        """Alur penuh: pembaca video -> on_frame -> pipeline -> anotasi di JPEG yang dikirim."""
        try: import cv2, numpy as np  # noqa
        except ImportError: self.skipTest("opencv tidak ada")
        from apps.dashboard.detection.manager import DetectionManager
        from apps.dashboard.streaming.config import StreamConfig
        from apps.dashboard.streaming.manager import StreamManager
        d = tempfile.mkdtemp(); (Path(d) / "cam1.json").write_text(json.dumps(LINE))
        dm = DetectionManager({"fps": 25.0, "calibration_dir": d}, detector_factory=lambda cfg: FakeDetector())
        cam = {"id": "cam1", "detect": True}
        pipe = dm.ensure(cam); self.assertIs(dm.ensure(cam), pipe); self.assertIsNone(dm.ensure({"id": "x"}))
        sm = StreamManager(StreamConfig(max_fps=50.0), reap_interval=60)
        with tempfile.TemporaryDirectory() as vd:
            reader = sm.ensure("cam1", self.video(vd, 400), on_frame=pipe.submit, annotate=pipe.annotate, keep_alive=pipe.active)
            self.assertTrue(wait_for(lambda: pipe.frame()["totals"]["in"] >= 1, 10))
            jpeg = reader.latest_jpeg(); img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            lines = (np.abs(img.astype(int) - img[0, 0].astype(int)).sum(axis=2) > 120).sum()
            self.assertGreater(int(lines), 200)               # ada garis/kotak berwarna di atas latar polos
            sm.shutdown(); dm.shutdown()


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
        from apps.dashboard.detection.model import YoloTracker
        m = YoloTracker({"model": "m.pt", "conf": 0.3, "imgsz": 640, "tracker": "bytetrack.yaml", "device": ""})
        people, ms = m.detect(np.zeros((720, 1280, 3), np.uint8))
        self.assertEqual([p["id"] for p in people], [4, 5])           # bbox nol dibuang
        self.assertAlmostEqual(people[0]["bbox"][0], 100 / 1280); self.assertAlmostEqual(people[0]["bbox"][3], 500 / 720)
        self.assertEqual(people[1]["bbox"][0], 0.0)                    # dipotong ke tepi frame
        self.assertEqual(calls[0]["classes"], [0]); self.assertTrue(calls[0]["persist"]); self.assertNotIn("device", calls[0])
        self.assertEqual(m.detect(np.zeros((720, 1280, 3), np.uint8))[0], [])
        del sys.modules["ultralytics"]

    def test_tanpa_ultralytics(self):
        from apps.dashboard.detection.model import DetectorUnavailable, YoloTracker
        sys.modules["ultralytics"] = None
        with self.assertRaises(DetectorUnavailable) as c:
            YoloTracker({"model": "x"})
        self.assertIn("pip install", str(c.exception)); del sys.modules["ultralytics"]


ZK = {"line": None, "zones": [{"id": "k", "name": "Kasir", "min_dwell_s": 3,
                               "polygon": [[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]]}]}


class Dwell(unittest.TestCase):
    def feed(self, a, cal, t0, t1, x, y, tid=1, dt=1.0):
        t = t0
        while t <= t1:
            a.update(t, [person(tid, x, y)], cal); t += dt

    def test_kunjungan_dicatat_saat_keluar(self):
        a = CameraAnalytics(); cal = calibration.validate(ZK)
        self.feed(a, cal, 0, 1, 0.8, 0.4)
        self.feed(a, cal, 2, 11, 0.2, 0.4)
        self.assertEqual(a.zone_stats(cal["zones"])[0]["visits"], 0)       # belum keluar
        self.assertEqual(a.zone_stats(cal["zones"])[0]["inside"], 1)
        self.feed(a, cal, 12, 12, 0.8, 0.4)
        s = a.zone_stats(cal["zones"])[0]
        self.assertEqual((s["visits"], s["inside"]), (1, 0))
        self.assertAlmostEqual(s["avg_s"], 10.0, places=1)
        ev = [e for e in a.events if e["type"] == "zone_out"]
        self.assertEqual(ev[0]["dwell_s"], 10.0)

    def test_di_bawah_min_dwell_diabaikan(self):
        a = CameraAnalytics(); cal = calibration.validate(ZK)
        self.feed(a, cal, 0, 0, 0.8, 0.4); self.feed(a, cal, 1, 2, 0.2, 0.4); self.feed(a, cal, 3, 3, 0.8, 0.4)
        self.assertEqual(a.zone_stats(cal["zones"])[0]["visits"], 0)

    def test_track_hilang_menutup_kunjungan(self):
        a = CameraAnalytics(); cal = calibration.validate(ZK)
        self.feed(a, cal, 0, 10, 0.2, 0.4)
        a.update(100, [], cal)                                             # track kedaluwarsa
        s = a.zone_stats(cal["zones"])[0]
        self.assertEqual(s["visits"], 1); self.assertAlmostEqual(s["max_s"], 10.0, places=1)

    def test_median_p90_dan_zona_dihapus(self):
        a = CameraAnalytics(); cal = calibration.validate(ZK)
        t = 0.0
        for tid, d in enumerate([4, 6, 10, 20], start=1):
            self.feed(a, cal, t, t + d, 0.2, 0.4, tid=tid); self.feed(a, cal, t + d + 1, t + d + 1, 0.8, 0.4, tid=tid)
            t += d + 5
        s = a.zone_stats(cal["zones"])[0]
        self.assertEqual(s["visits"], 4); self.assertEqual(s["median_s"], 9.0); self.assertEqual(s["max_s"], 21.0)
        self.assertGreater(s["p90_s"], s["median_s"])
        empty = calibration.validate({"line": None, "zones": []})
        a.update(t + 1, [person(9, 0.2, 0.4)], empty)                      # zona dihapus: tidak error
        self.assertEqual(a.zone_stats([]), [])


class Persist(unittest.TestCase):
    def test_validasi_zona(self):
        c = calibration.validate({"zones": [{"id": "a", "name": "  A  ", "polygon": [[0, 0], [1, 0], [1, 1]]}]})
        self.assertEqual(c["zones"][0]["name"], "A"); self.assertEqual(c["zones"][0]["min_dwell_s"], 3.0)
        bad = [
            {"zones": "x"},
            {"zones": [{"id": "a", "name": "A", "polygon": [[0, 0], [1, 1]]}]},
            {"zones": [{"id": "a", "name": "A", "polygon": [[0, 0], [2, 0], [1, 1]]}]},
            {"zones": [{"id": "a", "name": "A", "polygon": [[0, 0], [1, 0], [1, 1]]}] * 2},
            {"zones": [{"id": "a", "name": "A", "min_dwell_s": 99999, "polygon": [[0, 0], [1, 0], [1, 1]]}]},
            {"zones": [{"id": "a b", "name": "A", "polygon": [[0, 0], [1, 0], [1, 1]]}]},
            {"zones": [{"id": "z%d" % i, "name": "n", "polygon": [[0, 0], [1, 0], [1, 1]]}
                       for i in range(calibration.MAX_ZONES + 1)]},
        ]
        for b in bad:
            with self.assertRaises(calibration.CalibrationError, msg=str(b)[:60]):
                calibration.validate(b)

    def test_simpan_dan_muat(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(calibration.load(d, "cam1")["zones"], [])
            saved = calibration.save(d, "cam1", ZK)
            self.assertEqual(calibration.load(d, "cam1"), saved)
            self.assertEqual([f for f in os.listdir(d)], ["cam1.json"])    # tanpa sisa berkas sementara
            with self.assertRaises(calibration.CalibrationError):
                calibration.save(d, "cam1", {"zones": [{"id": "x"}]})
            self.assertEqual(calibration.load(d, "cam1"), saved)           # gagal simpan tidak merusak berkas lama
            with self.assertRaises(Exception):
                calibration.save(d, "../evil", ZK)
            Path(d, "cam1.json").write_text("{rusak")
            with self.assertRaises(calibration.CalibrationError):
                calibration.load(d, "cam1")


if __name__ == "__main__":
    unittest.main()
