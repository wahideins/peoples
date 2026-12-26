"""Peran Owner/Staff: zona khusus staf dan tanda manual dikeluarkan dari hitungan pengunjung."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from apps.dashboard.detection import calibration  # noqa: E402
from apps.dashboard.detection.analytics import CameraAnalytics  # noqa: E402

LINE = {"p1": [0.0, 0.5], "p2": [1.0, 0.5], "inside": [0.5, 0.9], "label": "Pintu"}
VISIT_ZONE = {"id": "kasir", "name": "Kasir", "min_dwell_s": 1, "polygon": [[0, 0.55], [1, 0.55], [1, 1], [0, 1]]}
STAFF_ZONE = {"id": "dapur", "name": "Dapur", "min_dwell_s": 1, "staff": True, "polygon": [[0, 0], [1, 0], [1, 0.3], [0, 0.3]]}
CAL = {"line": LINE, "zones": [STAFF_ZONE, VISIT_ZONE]}


def person(tid, foot_y, x=0.5):
    return {"id": tid, "bbox": [x - 0.05, foot_y - 0.2, 0.1, 0.2], "conf": 0.9}


def walk(a, tid, ys, t0=0.0, step=0.5):
    t = t0
    for y in ys:
        a.update(t, [person(tid, y)], CAL)
        t += step
    return t


class RoleTests(unittest.TestCase):
    def test_visitor_baseline_counts(self):
        a = CameraAnalytics()
        walk(a, 1, [0.4, 0.45, 0.6, 0.7, 0.7, 0.7, 0.7])          # luar -> dalam, lalu diam di zona Kasir
        self.assertEqual(a.total_in, 1)
        walk(a, 1, [0.4], t0=10)
        self.assertEqual(a.zone_stats([VISIT_ZONE])[0]["visits"], 1)

    def test_manual_staff_tag_not_counted(self):
        a = CameraAnalytics()
        a.update(0, [person(7, 0.4)], CAL)
        self.assertTrue(a.set_tag(7, "staff", "S-01"))
        walk(a, 7, [0.45, 0.6, 0.7, 0.7, 0.7, 0.7], t0=0.5)
        self.assertEqual((a.total_in, a.total_out), (0, 0))
        stats = a.zone_stats([VISIT_ZONE])[0]
        self.assertEqual((stats["visits"], stats["inside"]), (0, 0))
        det = a.last["detections"][0]
        self.assertEqual((det["role"], det["label"], det["dwell_s"]), ("staff", "S-01", 0.0))
        self.assertEqual(a.snapshot(a.last["ts"])["totals"]["staff"], 1)
        self.assertFalse([e for e in a.events if e["id"] == 7])

    def test_staff_zone_marks_track_staff_sticky(self):
        a = CameraAnalytics()
        t = walk(a, 3, [0.25, 0.25])                       # di zona staf
        walk(a, 3, [0.4, 0.6, 0.7, 0.7, 0.7], t0=t)        # lalu keluar ke area pengunjung
        self.assertEqual(a.total_in, 0)
        self.assertEqual(a.last["detections"][0]["role"], "staff")
        self.assertEqual(a.zone_stats([STAFF_ZONE, VISIT_ZONE])[0]["id"], "kasir")   # zona staf tidak punya statistik

    def test_force_visitor_overrides_staff_zone(self):
        a = CameraAnalytics()
        a.update(0, [person(4, 0.25)], CAL)
        self.assertEqual(a.last["detections"][0]["role"], "staff")
        a.set_tag(4, "visitor")
        a.update(0.5, [person(4, 0.25)], CAL)
        self.assertIsNone(a.last["detections"][0]["role"])
        a.set_tag(4, "auto")
        a.update(1.0, [person(4, 0.25)], CAL)
        self.assertEqual(a.last["detections"][0]["role"], "staff")

    def test_tag_validation_and_cleanup(self):
        a = CameraAnalytics()
        self.assertFalse(a.set_tag(99, "staff"))           # track tidak dikenal
        a.update(0, [person(1, 0.4)], CAL)
        with self.assertRaises(ValueError):
            a.set_tag(1, "bos")
        a.set_tag(1, "owner", "  Pak   Budi " + "x" * 50)
        self.assertEqual(len(a.tags[1]["label"]), 24)
        self.assertTrue(a.tags[1]["label"].startswith("Pak Budi"))
        a.update(100, [], CAL)                             # track kedaluwarsa -> tanda ikut hilang
        self.assertNotIn(1, a.tags)

    def test_calibration_staff_flag(self):
        v = calibration.validate({"zones": [{"id": "a", "polygon": [[0, 0], [1, 0], [1, 1]], "staff": True},
                                            {"id": "b", "polygon": [[0, 0], [1, 0], [1, 1]], "staff": "ya"}]})
        self.assertTrue(v["zones"][0]["staff"])
        self.assertNotIn("staff", v["zones"][1])


if __name__ == "__main__":
    unittest.main()
