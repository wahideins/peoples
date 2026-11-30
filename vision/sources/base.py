from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
import numpy as np

@dataclass
class Frame:
    image: np.ndarray
    captured_at: float  # monotonic timestamp used for pipeline latency
    source_fps: float = 0.0

class VideoSource(ABC):
    @abstractmethod
    def start(self) -> None: ...
    @abstractmethod
    def read_latest(self) -> Optional[Frame]: ...
    @abstractmethod
    def stop(self) -> None: ...
