import time
from collections import deque

class RollingFPS:
    def __init__(self, window=30):
        self.times = deque(maxlen=window)
    def tick(self):
        now = time.perf_counter()
        self.times.append(now)
    @property
    def fps(self):
        if len(self.times) < 2:
            return 0.0
        elapsed = self.times[-1] - self.times[0]
        return (len(self.times)-1) / elapsed if elapsed > 0 else 0.0
