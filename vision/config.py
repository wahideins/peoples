"""Environment-driven configuration for PeopleSense Milestone 1."""
from dataclasses import dataclass
import os

def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}

@dataclass(frozen=True)
class Config:
    source: str = os.getenv("PS_SOURCE", "rtsp")
    rtsp_url: str = os.getenv("PS_RTSP_URL", "")
    file_path: str = os.getenv("PS_VIDEO_FILE", "")
    model: str = os.getenv("PS_MODEL", "yolo11n.pt")
    device: str = os.getenv("PS_DEVICE", "auto")  # auto | cpu | cuda | cuda:0
    confidence: float = float(os.getenv("PS_CONF", "0.35"))
    image_size: int = int(os.getenv("PS_IMGSZ", "640"))
    person_class_id: int = int(os.getenv("PS_PERSON_CLASS", "0"))
    reconnect_delay: float = float(os.getenv("PS_RECONNECT_DELAY", "2"))
    max_reconnect_delay: float = float(os.getenv("PS_MAX_RECONNECT_DELAY", "15"))
    preview: bool = _env_bool("PS_PREVIEW", True)
    stream_fps_limit: float = float(os.getenv("PS_FPS_LIMIT", "0"))  # 0 = no cap
    log_level: str = os.getenv("PS_LOG_LEVEL", "INFO")

TRACKER_CONFIG = os.getenv("PS_TRACKER", "vision/tracking/bytetrack_peoplesense.yaml")
TRACK_CONFIDENCE = float(os.getenv("PS_TRACK_CONF", "0.10"))
TRACK_BUFFER = 60  # must match track_buffer in bytetrack_peoplesense.yaml
TRAIL_LENGTH = int(os.getenv("PS_TRAIL_LENGTH", "20"))
