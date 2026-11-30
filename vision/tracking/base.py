from dataclasses import dataclass

@dataclass
class Track:
    track_id: int
    xyxy: tuple[int, int, int, int]
    confidence: float
    class_id: int

class Tracker:
    def update(self, frame):
        raise NotImplementedError
    def reset(self):
        raise NotImplementedError
