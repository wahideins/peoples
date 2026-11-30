from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List
import numpy as np

@dataclass
class Detection:
    xyxy: tuple[int, int, int, int]
    confidence: float
    class_id: int

class Detector(ABC):
    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[Detection]: ...
    @property
    @abstractmethod
    def backend_name(self) -> str: ...
