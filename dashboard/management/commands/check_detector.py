import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

<<<<<<< HEAD
from dashboard import cameras
from dashboard.detector.model import DetectorUnavailable, YoloTracker
from dashboard.streaming.capture import CaptureUnavailable, open_capture
from dashboard.streaming.config import load_config
=======
from detection.model import DetectorUnavailable, YoloTracker
from camera.capture import CaptureUnavailable, open_capture
from camera.config import load_config
>>>>>>> fc4503bdb38f90310525c4b4e6376e4b5ba8b00d


class Command(BaseCommand):
    help = "Uji model deteksi dan stream kamera (tanpa menjalankan server): muat model, baca frame, ukur ms/frame."

    def add_arguments(self, parser):
        parser.add_argument("--camera", help="Hanya kamera dengan id ini")
        parser.add_argument("--frames", type=int, default=10, help="Jumlah frame diuji (default 10)")

    def handle(self, *args, **opts):
        cams = [c for c in cameras.all_cameras() if c.get("detect") and (not opts["camera"] or c["id"] == opts["camera"])]
        if not cams:
            raise CommandError('Tidak ada kamera dengan deteksi aktif. Set PS_DETECT=true (atau "detect": true di PS_CAMERAS) pada kamera bermode rtsp.')
        cfg = settings.DETECTOR
        self.stdout.write(f"Memuat model {cfg['model']} …")
        failed = False
        for cam in cams:
            try:
                model = YoloTracker(cfg)
                model.warmup()
            except DetectorUnavailable as exc:
                raise CommandError(str(exc))
            except Exception as exc:
                raise CommandError(f"[{cam['id']}] model gagal dijalankan: {exc}")
            self.stdout.write(f"[{cam['id']}] membuka stream …")
            try:
                cap = open_capture(cam["rtsp_url"], load_config())
            except CaptureUnavailable as exc:
                raise CommandError(str(exc))
            if not cap.isOpened():
                cap.release()
                self.stdout.write(self.style.ERROR(f"[{cam['id']}] GAGAL membuka stream. Periksa URL, kata sandi, channel, dan batas koneksi kamera."))
                failed = True
                continue
            times, people, got = [], 0, 0
            deadline = time.time() + 30
            while got < opts["frames"] and time.time() < deadline:
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                found, ms = model.detect(frame)
                got += 1
                if got > 1:  # frame pertama sering lebih lambat
                    times.append(ms)
                people = len(found)
            cap.release()
            if not times:
                self.stdout.write(self.style.ERROR(f"[{cam['id']}] GAGAL: tidak ada frame yang bisa dibaca."))
                failed = True
                continue
            avg = sum(times) / len(times)
            self.stdout.write(self.style.SUCCESS(
                f"[{cam['id']}] OK: rata-rata {avg:.0f} ms/frame (maks ~{1000 / avg:.1f} FPS), orang terdeteksi di frame terakhir: {people}"))
        if failed:
            raise CommandError("Pemeriksaan gagal.")
