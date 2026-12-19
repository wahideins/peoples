import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from dashboard.detector.capture import Capture
from dashboard.detector.model import DetectorUnavailable, YoloTracker
from dashboard.detector.runner import CameraWorker
from dashboard.detector.server import make_server


class Command(BaseCommand):
    help = "Jalankan worker deteksi orang (YOLO + tracking) untuk kamera ber-detect aktif."

    def add_arguments(self, parser):
        parser.add_argument("--camera", help="Hanya kamera dengan id ini")
        parser.add_argument("--check", action="store_true", help="Muat model, buka stream, uji beberapa frame, lalu keluar")

    def handle(self, *args, **opts):
        cams = [c for c in settings.CAMERAS if c.get("detect") and (not opts["camera"] or c["id"] == opts["camera"])]
        if not cams:
            raise CommandError("Tidak ada kamera dengan deteksi aktif. Set PS_DETECT=true (atau \"detect\": true di PS_CAMERAS) dan pastikan mode bukan demo.")
        cfg = settings.DETECTOR
        out = self.stdout.write
        out(f"Memuat model {cfg['model']} …")
        try:
            # satu model per kamera: tracker menyimpan state per instance
            detectors = {c["id"]: YoloTracker(cfg) for c in cams}
        except DetectorUnavailable as exc:
            raise CommandError(str(exc))
        workers = {}
        for c in cams:
            w = CameraWorker(c, cfg, lambda src: Capture(src), detectors[c["id"]], log=out)
            workers[c["id"]] = w
        if opts["check"]:
            return self._check(workers, cfg)
        server = make_server(cfg["host"], cfg["port"], workers)
        for w in workers.values():
            w.start()
        out(self.style.SUCCESS(f"Worker aktif di http://{cfg['host']}:{cfg['port']} untuk: {', '.join(workers)}. Ctrl+C untuk berhenti."))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            for w in workers.values():
                w.stop()
            server.server_close()

    def _check(self, workers, cfg):
        ok_all = True
        for cid, w in workers.items():
            self.stdout.write(f"[{cid}] membuka sumber video dan menguji model …")
            try:
                w.detector.warmup()
            except Exception as exc:
                raise CommandError(f"[{cid}] warmup model gagal: {exc}")
            w.start()
            deadline = time.time() + 25
            while time.time() < deadline and (w.analytics.last["ts"] is None or w.analytics.fps is None):
                time.sleep(0.3)
            snap = w.frame()
            w.stop()
            if snap["inference_ms"] is None:
                ok_all = False
                self.stdout.write(self.style.ERROR(f"[{cid}] GAGAL: {w.capture.error or snap['message']}"))
            else:
                self.stdout.write(self.style.SUCCESS(
                    f"[{cid}] OK: {snap['inference_ms']} ms/frame, orang terdeteksi saat ini: {len(snap['detections'])}"))
        if not ok_all:
            raise CommandError("Pemeriksaan gagal.")
