"""Detektor orang berformat ONNX (onnxruntime, CPU) + pelacak IoU sederhana. Cara kerja sama dengan TrafficSense.

Ekspor model (di komputer berinternet), mis. YOLO11 nano:
    pip install ultralytics
    yolo export model=yolo11n.pt format=onnx imgsz=640
lalu taruh berkas .onnx di folder models/ dan pilih di halaman Pengaturan. Yang dipakai hanya kelas COCO 0 (person).
Lebih ringan daripada PyTorch untuk komputer tanpa GPU: tidak perlu ultralytics/torch saat berjalan.
"""
import logging
import time

import numpy as np

LOG = logging.getLogger(__name__)
PERSON_CLASS = 0


class DetectorUnavailable(RuntimeError):
    """Model/pustaka belum siap. Pesannya aman ditampilkan ke pengguna."""


def iou_matrix(a, b):
    """IoU antara array (N,4) dan (M,4) berformat x1,y1,x2,y2."""
    a = np.asarray(a, dtype=np.float32).reshape(-1, 4)
    b = np.asarray(b, dtype=np.float32).reshape(-1, 4)
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)), dtype=np.float32)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / np.maximum(area_a[:, None] + area_b[None, :] - inter, 1e-6)


def nms(boxes, scores, iou_threshold):
    order = np.argsort(-scores)
    keep = []
    while len(order):
        i = order[0]
        keep.append(int(i))
        if len(order) == 1:
            break
        ious = iou_matrix(boxes[i:i + 1], boxes[order[1:]])[0]
        order = order[1:][ious <= iou_threshold]
    return keep


def letterbox(frame, size):
    """Ubah ukuran dengan menjaga rasio, isi sisanya abu-abu. Kembalikan (gambar, skala, pad_x, pad_y)."""
    import cv2

    h, w = frame.shape[:2]
    scale = min(size[0] / w, size[1] / h)
    new_w, new_h = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size[1], size[0], 3), 114, dtype=np.uint8)
    pad_x, pad_y = (size[0] - new_w) // 2, (size[1] - new_h) // 2
    canvas[pad_y:pad_y + new_h, pad_x:pad_x + new_w] = resized
    return canvas, scale, pad_x, pad_y


def decode_output(output, *, conf, nms_iou, scale, pad_x, pad_y, frame_w, frame_h):
    """Keluaran mentah YOLO -> daftar (x1, y1, x2, y2, skor) orang pada koordinat frame asli.

    Mendukung (1, 4+nc, N) / (1, N, 4+nc) (YOLOv8/v11) dan (1, N, 6) end-to-end (x1, y1, x2, y2, skor, kelas).
    """
    out = np.asarray(output)
    if out.ndim == 3:
        out = out[0]
    if out.ndim != 2:
        raise ValueError(f"Bentuk keluaran model tidak dikenal: {np.asarray(output).shape}")

    if out.shape[1] == 6 and out.shape[0] != 6:  # end-to-end
        xyxy, scores, class_ids = out[:, :4].astype(np.float32), out[:, 4].astype(np.float32), out[:, 5].astype(int)
        ok = scores >= conf
        xyxy, scores, class_ids = xyxy[ok], scores[ok], class_ids[ok]
        already_nms = True
    else:
        if out.shape[0] < out.shape[1]:  # (4+nc, N) -> (N, 4+nc)
            out = out.T
        if out.shape[1] < 5:
            raise ValueError("Keluaran model tidak memuat skor kelas.")
        cls_scores = out[:, 4:]
        class_ids = cls_scores.argmax(axis=1)
        scores = cls_scores[np.arange(len(out)), class_ids]
        ok = scores >= conf
        out, scores, class_ids = out[ok], scores[ok], class_ids[ok]
        cx, cy, w, h = out[:, 0], out[:, 1], out[:, 2], out[:, 3]
        xyxy = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1)
        already_nms = False

    wanted = class_ids == PERSON_CLASS
    xyxy, scores = xyxy[wanted], scores[wanted]
    if len(xyxy) == 0:
        return []
    if not already_nms:
        keep = nms(xyxy, scores, nms_iou)
        xyxy, scores = xyxy[keep], scores[keep]

    xyxy = xyxy.copy()
    xyxy[:, [0, 2]] = np.clip((xyxy[:, [0, 2]] - pad_x) / scale, 0, frame_w)
    xyxy[:, [1, 3]] = np.clip((xyxy[:, [1, 3]] - pad_y) / scale, 0, frame_h)
    return [(float(b[0]), float(b[1]), float(b[2]), float(b[3]), float(s))
            for b, s in zip(xyxy, scores) if b[2] - b[0] > 1 and b[3] - b[1] > 1]


class IouTracker:
    """Pelacak greedy berbasis IoU. Objek baru dipastikan dulu (min_hits) sebelum diberi ID yang dikeluarkan."""

    def __init__(self, max_age=1.5, min_hits=2, iou_min=0.25):
        self.max_age, self.min_hits, self.iou_min = max_age, min_hits, iou_min
        self.reset()

    def reset(self):
        self._tracks = []   # dict: id (None sampai terkonfirmasi), box, hits, t
        self._next = 1

    def update(self, t, detections):
        """detections: [(x1,y1,x2,y2,score)] -> [(id, (x1,y1,x2,y2), score)] hanya yang sudah terkonfirmasi."""
        self._tracks = [tr for tr in self._tracks if t - tr["t"] <= self.max_age]
        boxes = [d[:4] for d in detections]
        iou = iou_matrix([tr["box"] for tr in self._tracks], boxes)
        used_t, used_d, pairs = set(), set(), []
        if iou.size:
            for flat in np.argsort(-iou, axis=None):
                ti, di = divmod(int(flat), iou.shape[1])
                if iou[ti, di] < self.iou_min:
                    break
                if ti in used_t or di in used_d:
                    continue
                used_t.add(ti); used_d.add(di); pairs.append((ti, di))
        out = []
        for ti, di in pairs:
            tr = self._tracks[ti]
            tr.update(box=boxes[di], t=t, hits=tr["hits"] + 1, score=detections[di][4])
            self._confirm(tr)
        for di, d in enumerate(detections):
            if di not in used_d:
                tr = {"id": None, "box": boxes[di], "hits": 1, "t": t, "score": d[4]}
                self._confirm(tr)
                self._tracks.append(tr)
        for tr in self._tracks:
            if tr["t"] == t and tr["id"] is not None:
                out.append((tr["id"], tuple(tr["box"]), tr["score"]))
        return out

    def _confirm(self, tr):
        if tr["id"] is None and tr["hits"] >= self.min_hits:
            tr["id"] = self._next
            self._next += 1


class OnnxTracker:
    """detect(frame_bgr) -> (people, inference_ms); people = [{id, bbox:[x,y,w,h] norm, conf}] (sama dengan YoloTracker)."""

    def __init__(self, cfg, session=None):
        self.cfg = cfg
        self._session = session if session is not None else self._open_session(cfg["model"])
        inp = self._session.get_inputs()[0]
        self._input_name = inp.name
        shape = inp.shape  # [1, 3, H, W]; bisa dinamis (string/None)
        imgsz = int(cfg.get("imgsz", 640))
        h = shape[2] if isinstance(shape[2], int) else imgsz
        w = shape[3] if isinstance(shape[3], int) else imgsz
        self._size = (int(w), int(h))
        self._tracker = IouTracker(max_age=float(cfg.get("track_max_age", 1.5)), min_hits=int(cfg.get("track_min_hits", 2)))

    @staticmethod
    def _open_session(path):
        if not path:
            raise DetectorUnavailable("Model deteksi belum dipilih.")
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise DetectorUnavailable("Pustaka onnxruntime belum terpasang. Jalankan: pip install onnxruntime") from exc
        try:
            return ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        except Exception as exc:  # noqa: BLE001 - berkas hilang/rusak
            LOG.error("Gagal memuat model %s: %s", path, exc)
            raise DetectorUnavailable("Model ONNX tidak dapat dimuat. Periksa berkas dan formatnya.") from exc

    def warmup(self, shape=(720, 1280, 3)):
        self.detect(np.zeros(shape, dtype=np.uint8))
        self.reset()

    def reset(self):
        self._tracker.reset()

    def detect(self, frame):
        h, w = frame.shape[:2]
        t0 = time.perf_counter()
        image, scale, pad_x, pad_y = letterbox(frame, self._size)
        blob = image[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0  # BGR->RGB, NCHW
        output = self._session.run(None, {self._input_name: blob[None]})[0]
        dets = decode_output(output, conf=float(self.cfg["conf"]), nms_iou=float(self.cfg.get("nms_iou", 0.5)),
                             scale=scale, pad_x=pad_x, pad_y=pad_y, frame_w=w, frame_h=h)
        tracked = self._tracker.update(time.monotonic(), dets)
        ms = (time.perf_counter() - t0) * 1000
        people = [{"id": int(i), "conf": float(s), "bbox": [x1 / w, y1 / h, (x2 - x1) / w, (y2 - y1) / h]}
                  for i, (x1, y1, x2, y2), s in tracked]
        return people, ms
