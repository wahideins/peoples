"""Konteks panel Analisis: bentuk data untuk template server-rendered."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

try:
    import django  # noqa: F401
except ImportError:  # sandbox tanpa Django
    conf = types.ModuleType("django.conf")
    conf.settings = types.SimpleNamespace()
    sys.modules.setdefault("django", types.ModuleType("django"))
    sys.modules["django.conf"] = conf

from apps.dashboard.services import panels  # noqa: E402


class PanelContextTests(unittest.TestCase):
    def test_clean_range(self):
        self.assertEqual(panels.clean_range("7d"), "7d")
        self.assertEqual(panels.clean_range("ngawur"), "today")
        self.assertEqual(panels.clean_range(None), "today")

    def test_traffic_bars_within_scale(self):
        for period in ("today", "7d"):
            t = panels.traffic(period)
            self.assertTrue(t["bars"])
            for b in t["bars"]:
                self.assertTrue(0 <= b["in_h"] <= 100 and 0 <= b["out_h"] <= 100)
            self.assertEqual(t["y_mid"], t["y_max"] // 2)

    def test_demographics_gender_sums_to_100(self):
        d = panels.demographics("today")
        self.assertAlmostEqual(sum(g["pct"] for g in d["gender"]), 100, delta=0.5)
        self.assertEqual(len(d["age"]), 7)

    def test_queue_and_heatmap(self):
        q = panels.queue()
        self.assertTrue(all(0 <= l["pct"] <= 100 for l in q["lanes"]))
        self.assertEqual(len(q["bars"]), 30)
        h = panels.heatmap("today")
        self.assertTrue(h["cells"])
        self.assertEqual([z["pct"] for z in h["ranking"]], sorted((z["pct"] for z in h["zones"]), reverse=True))

    def test_dwell_mock_rows(self):
        with mock.patch.object(panels.dwell_service, "payload", return_value={
                "source": "mock", "unit": "menit", "zones": [{"name": "A", "visitors": 1200, "avg": 2.0, "median": 1.0, "p90": 4.0}]}):
            d = panels.dwell(None)
        self.assertFalse(d["real"])
        self.assertEqual(d["rows"][0]["visitors"], "1.200")
        self.assertEqual(d["rows"][0]["pct"], 100.0)

    def test_dwell_real_formats_seconds(self):
        with mock.patch.object(panels.dwell_service, "payload", return_value={
                "source": "model", "unit": "detik", "camera_name": "C", "zones": [{"name": "A", "visitors": 3, "avg": 75, "median": 30, "p90": 120}]}):
            d = panels.dwell("c")
        self.assertTrue(d["real"])
        self.assertEqual((d["rows"][0]["avg"], d["rows"][0]["median"]), ("1:15", "30 dtk"))


if __name__ == "__main__":
    unittest.main()
