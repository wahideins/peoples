"""Tes statistik zona. Jalankan: python -m unittest tests.test_zones -v"""
import json
import tempfile
import unittest

import numpy as np

from analytics import calibration
from analytics.analytics import CameraAnalytics
from analytics.zones import ZoneTracker

ZONE = [{"id": "k", "name": "Kasir", "polygon": [[0, 0], [0.5, 0], [0.5, 0.5], [0, 0.5]]}]


def walk(tracker, steps, tid=1):
    out = None
    for t, zid in steps:
        tracker.sync(ZONE)
        tracker.expire(t)
        out = tracker.observe(t, tid, zid)
        tracker.update_peaks()
    return out


class Zones(unittest.TestCase):
    def test_goyangan_di_batas_tidak_mengulang_timer(self):
        z = ZoneTracker()
        steps = [(i * 0.2, "k") for i in range(20)] + [(4.0, None), (4.2, "k"), (4.4, None), (4.6, "k"), (6.0, "k")]
        zid, dwell, _ = walk(z, steps)
        self.assertEqual((zid, round(dwell, 1)), ("k", 6.0))
        self.assertEqual(z.snapshot(6.0, ZONE)[0]["visits"], 1)

    def test_keluar_menutup_kunjungan(self):
        z = ZoneTracker()
        walk(z, [(i * 0.5, "k") for i in range(11)] + [(5.5 + i * 0.5, None) for i in range(4)])
        row = z.snapshot(7.0, ZONE)[0]
        self.assertEqual((row["count"], row["total_s"], row["hot"]), (0, 5.5, True))

    def test_orang_hilang_dihitung_sampai_terakhir_terlihat(self):
        z = ZoneTracker()
        walk(z, [(i * 0.5, "k") for i in range(9)])
        row = z.snapshot(100.0, ZONE)[0]
        self.assertEqual((row["count"], row["total_s"], row["peak"]), (0, 4.0, 1))

    def test_zona_digambar_ulang_mulai_dari_nol(self):
        z = ZoneTracker()
        walk(z, [(i * 0.5, "k") for i in range(9)])
        new = [{**ZONE[0], "polygon": [[0, 0], [1, 0], [1, 1]]}]
        self.assertEqual(z.snapshot(4.0, new)[0]["visits"], 0)

    def test_lewat_analytics_dan_simpan_kalibrasi(self):
        with tempfile.TemporaryDirectory() as d:
            calib = calibration.save(d, "cam1", {"zones": ZONE})
            self.assertEqual(calibration.CalibrationStore(d, "cam1").get()["zones"], calib["zones"])
        a = CameraAnalytics()
        for i in range(11):
            a.update(i * 0.5, [{"id": 7, "conf": 0.9, "bbox": [0.1, 0.1, 0.1, 0.2]}], calib)
        row = a.zone_summary(5.0, calib["zones"])[0]
        self.assertEqual((row["count"], row["people"]), (1, [{"id": 7, "dwell_s": 5.0}]))

    def test_hasil_bisa_dijadikan_json_walau_detektor_memberi_numpy(self):
        a = CameraAnalytics()
        calib = {"line": None, "zones": ZONE}
        box = [np.float32(v) for v in (0.1, 0.1, 0.1, 0.2)]
        for i in range(4):
            a.update(i * 0.5, [{"id": 1, "conf": np.float32(0.9), "bbox": box}], calib)
        json.dumps(a.snapshot(1.5))
        json.dumps(a.zone_summary(1.5, ZONE))


if __name__ == "__main__":
    unittest.main()
