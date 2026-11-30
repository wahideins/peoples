"""Rolling real-time pipeline metrics."""
import time
from collections import deque

class RollingFPS:
    """Rolling FPS over a time window; avoids long warm-up from fixed N frames."""
    def __init__(self, window_seconds=2.0):
        self.window_seconds=float(window_seconds)
        self.times=deque()
    def tick(self, now=None):
        t=time.perf_counter() if now is None else now
        self.times.append(t)
        cutoff=t-self.window_seconds
        while self.times and self.times[0]<cutoff:
            self.times.popleft()
    @property
    def fps(self):
        if len(self.times)<2: return 0.0
        span=self.times[-1]-self.times[0]
        return (len(self.times)-1)/span if span>0 else 0.0

class PipelineMetrics:
    def __init__(self,window_seconds=2.0):
        self.ingest=RollingFPS(window_seconds)
        self.inference=RollingFPS(window_seconds)
        self.inference_ms=0.0
        self.capture_age_ms=0.0
        self.dropped=0
    def capture_tick(self,now=None):
        self.ingest.tick(now)
    def inference_tick(self,frame,elapsed_ms,now=None):
        now=time.perf_counter() if now is None else now
        self.inference.tick(now)
        self.inference_ms=float(elapsed_ms)
        # frame.captured_at is monotonic timestamp (not wall clock).
        self.capture_age_ms=max(0.0,(now-frame.captured_at)*1000.0)
