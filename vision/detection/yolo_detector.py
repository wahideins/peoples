"""Ultralytics YOLO detector. Person class only; CPU/GPU selected via device setting."""
from typing import List
import numpy as np
from .base import Detection, Detector

class YOLODetector(Detector):
    def __init__(self, model_path: str, device: str = "auto", confidence: float = .35, image_size: int = 640, person_class_id: int = 0):
        from ultralytics import YOLO
        self.model = YOLO(model_path)
        self.device = self._resolve_device(device)
        self.confidence = confidence
        self.image_size = image_size
        self.person_class_id = person_class_id
        self._device_name = self.device
        print(f"Detector initialized: model={model_path}, device={self.device}")

    @staticmethod
    def _resolve_device(requested: str) -> str:
        if requested.lower() != "auto":
            return requested
        try:
            import torch
            return "cuda:0" if torch.cuda.is_available() else "cpu"
        except ImportError:
            return "cpu"

    @property
    def backend_name(self):
        return f"YOLO ({self._device_name})"

    def detect(self, frame: np.ndarray) -> List[Detection]:
        result = self.model.predict(
            source=frame, conf=self.confidence, imgsz=self.image_size,
            classes=[self.person_class_id], device=self.device, verbose=False
        )[0]
        output = []
        if result.boxes is None:
            return output
        for box in result.boxes:
            xyxy = tuple(int(v) for v in box.xyxy[0].tolist())
            output.append(Detection(xyxy, float(box.conf[0]), int(box.cls[0])))
        return output
