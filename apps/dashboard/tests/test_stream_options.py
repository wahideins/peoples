"""Pengaturan stream per kamera: validasi, StreamConfig efektif, pembaca (resize, peringatan resolusi), manager."""
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

try:
    import django  # noqa: F401
except ImportError:
    conf = types.ModuleType("django.conf")
    conf.settings = types.SimpleNamespace()
    sys.modules.update({"django": types.ModuleType("django"), "django.conf": conf})

from apps.dashboard.services import cameras, stream_options  # noqa: E402
from apps.dashboard.streaming.config import StreamConfig  # noqa: E402


def wait_for(fn, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.05)
    return False


class Validate(unittest.TestCase):
    def test_kosong_dan_bersih(self):
        self.assertEqual(stream_options.validate(None), {})
        self.assertEqual(stream_options.validate({"max_width": "", "transport": "", "max_fps": None}), {})
        self.assertEqual(stream_options.validate({"max_width": "960", "max_fps": "7,5", "jpeg_quality": 70, "transport": "udp",
                                                  "detect_fps": "2", "min_width": 0}),
                         {"max_width": 960, "max_fps": 7.5, "jpeg_quality": 70, "transport": "udp", "detect_fps": 2.0, "min_width": 0})

    def test_batas_dan_tipe(self):
        for bad in ({"max_width": 100}, {"max_width": 99999}, {"max_fps": 0}, {"max_fps": 61}, {"jpeg_quality": 10},
                    {"jpeg_quality": 99}, {"detect_fps": 0.1}, {"max_width": 640.5}, {"max_fps": "abc"}, {"max_fps": True},
                    {"max_fps": float("nan")}, {"transport": "http"}, {"min_width": 1280, "max_width": 640}, "x", []):
            with self.assertRaises(stream_options.OptionError, msg=repr(bad)):
                stream_options.validate(bad)

    def test_overrides_tahan_data_rusak(self):
        cam = {"stream": {"max_width": "abc", "max_fps": 10, "transport": "ftp", "jpeg_quality": 50, "x": 1}}
        self.assertEqual(stream_options.overrides(cam), {"max_fps": 10.0, "jpeg_quality": 50})
        self.assertEqual(stream_options.overrides({"stream": "x"}), {})

    def test_stream_config_efektif(self):
        base = StreamConfig()
        cfg = stream_options.stream_config({"stream": {"max_width": 640, "transport": "udp"}}, base)
        self.assertEqual((cfg.max_width, cfg.transport, cfg.max_fps), (640, "udp", base.max_fps))
        self.assertIs(stream_options.stream_config({}, base), base)


class CameraBuild(unittest.TestCase):
    def test_disimpan_dan_transport_hanya_rtsp(self):
        s = {"max_width": 800, "transport": "udp", "max_fps": 5}
        rtsp = cameras.build({"name": "A", "mode": "rtsp", "url": "rtsp://192.168.1.2/x", "stream": s})
        self.assertEqual(rtsp["stream"], {"max_width": 800, "transport": "udp", "max_fps": 5.0})
        m3 = cameras.build({"name": "B", "mode": "m3u8", "url": "http://192.168.1.2/a.m3u8", "stream": s})
        self.assertNotIn("transport", m3["stream"])
        self.assertNotIn("stream", cameras.build({"name": "C", "mode": "rtsp", "url": "rtsp://192.168.1.2/x"}))
        self.assertNotIn("stream", cameras.build({"name": "D", "mode": "demo", "stream": s}))
        with self.assertRaises(cameras.CameraError):
            cameras.build({"name": "E", "mode": "rtsp", "url": "rtsp://192.168.1.2/x", "stream": {"max_fps": 500}})

    def test_summary_memuat_stream_tanpa_rahasia(self):
        cam = {"id": "a", "name": "A", "mode": "rtsp", "rtsp_url": "rtsp://u:pw@192.168.1.2/x", "stream": {"max_fps": 5}}
        pub = cameras.summary(cam)
        self.assertEqual(pub["stream"], {"max_fps": 5.0}); self.assertNotIn("pw", str(pub))


class Reader(unittest.TestCase):
    def video(self, d, w=320, h=180, n=400):
        import cv2
        import numpy as np
        path = os.path.join(d, "v.avi")
        vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 25, (w, h))
        for i in range(n):
            vw.write(np.full((h, w, 3), i * 3 % 255, np.uint8))
        vw.release()
        return path

    def need_cv2(self):
        try:
            import cv2  # noqa: F401
        except ImportError:
            self.skipTest("opencv tidak ada")

    def test_resize_kualitas_dan_peringatan_min(self):
        self.need_cv2()
        import cv2
        import numpy as np
        from apps.dashboard.streaming.reader import LIVE, RtspReader
        with tempfile.TemporaryDirectory() as d:
            cfg = StreamConfig(max_fps=50.0, max_width=160, min_width=640)
            r = RtspReader("c", self.video(d), cfg)
            r.start()
            self.assertTrue(wait_for(lambda: r.status().state == LIVE and r.latest_jpeg()))
            img = cv2.imdecode(np.frombuffer(r.latest_jpeg(), np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(img.shape[1], 160)                       # diperkecil ke lebar maksimal
            self.assertIn("di bawah minimum 640", r.status().warning)  # sumber 320 < 640
            r.stop()

    def test_tanpa_peringatan_bila_cukup(self):
        self.need_cv2()
        from apps.dashboard.streaming.reader import LIVE, RtspReader
        with tempfile.TemporaryDirectory() as d:
            r = RtspReader("c", self.video(d), StreamConfig(max_fps=50.0, min_width=300, max_width=0))
            r.start()
            self.assertTrue(wait_for(lambda: r.status().state == LIVE))
            self.assertEqual(r.status().warning, "")
            r.stop()

    def test_batas_fps_kirim(self):
        self.need_cv2()
        from apps.dashboard.streaming.reader import LIVE, RtspReader
        with tempfile.TemporaryDirectory() as d:
            r = RtspReader("c", self.video(d, n=600), StreamConfig(max_fps=2.0))
            r.start()
            self.assertTrue(wait_for(lambda: r.status().state == LIVE and r.latest_jpeg()))
            time.sleep(2.5)
            self.assertLessEqual(r._frame_id, 8)                      # ~2 fps x 2,5 dtk (+ awal), bukan puluhan
            r.stop()


class Manager(unittest.TestCase):
    def test_opsi_berubah_memulai_ulang_reader(self):
        from apps.dashboard.streaming.manager import StreamManager

        class FakeReader:
            def __init__(self, code, url, cfg, **kw):
                self.cfg, self.stopped, self.n = cfg, False, 0
            def start(self): pass
            def stop(self): self.stopped = True

        m = StreamManager(StreamConfig(), reader_factory=FakeReader, reap_interval=60)
        a = m.ensure("c", "u", options={"max_width": 640})
        self.assertEqual(a.cfg.max_width, 640)
        self.assertIs(m.ensure("c", "u", options={"max_width": 640}), a)       # sama: dipakai ulang
        b = m.ensure("c", "u", options={"max_width": 800, "transport": "udp"})
        self.assertIsNot(a, b); self.assertTrue(a.stopped)
        self.assertEqual((b.cfg.max_width, b.cfg.transport), (800, "udp"))
        c = m.ensure("c", "u")                                                  # tanpa opsi: kembali ke bawaan
        self.assertEqual(c.cfg.max_width, StreamConfig().max_width)


class DetectFps(unittest.TestCase):
    def test_fps_deteksi_per_kamera(self):
        from apps.dashboard.detection.manager import DetectionManager
        seen = {}
        def factory(cam_id, det, cfg):
            seen[cam_id] = cfg["fps"]
            return types.SimpleNamespace(start=lambda: None, stop=lambda: None, active=True)
        dm = DetectionManager({"fps": 5.0}, detector_factory=lambda c: None, pipeline_factory=factory)
        dm.ensure({"id": "a", "detect": True, "stream": {"detect_fps": 2}})
        dm.ensure({"id": "b", "detect": True})
        self.assertEqual((seen["a"], seen["b"]), (2.0, 5.0))


if __name__ == "__main__":
    unittest.main()
