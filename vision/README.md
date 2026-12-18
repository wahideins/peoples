# PeopleSense Vision Pipeline — Milestone 1

A standalone pipeline (independent from Django): RTSP reader with latest-frame buffering,
person-only YOLO detections, preview bounding boxes, FPS and inference latency.

## Quick start

1. Install Python 3.10+ recommended.
2. Install OpenCV:
   `pip install opencv-python`
3. Install PyTorch using the official selector for your machine (CPU or CUDA), then:
   `pip install ultralytics`
4. Copy `.env.example` to `.env` and set your camera stream.
5. Start:
   `python -m vision.runner`

The YOLO model file is downloaded by Ultralytics on first run if not already present.
Default is `yolo11n.pt` (smallest nano model); change `PS_MODEL` as needed.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `PS_SOURCE` | `rtsp` | `rtsp` or `file` (local video testing) |
| `PS_RTSP_URL` | empty | CCTV RTSP URL; **keep credentials out of source control** |
| `PS_VIDEO_FILE` | empty | Local video path if `PS_SOURCE=file` |
| `PS_MODEL` | `yolo11n.pt` | Ultralytics model |
| `PS_DEVICE` | `auto` | `auto`, `cpu`, `cuda`, `cuda:0` |
| `PS_CONF` | `0.35` | Detection confidence threshold |
| `PS_IMGSZ` | `640` | Input size |
| `PS_PERSON_CLASS` | `0` | COCO person class |
| `PS_RECONNECT_DELAY` | `2` | initial retry seconds |
| `PS_MAX_RECONNECT_DELAY` | `15` | maximum retry seconds |
| `PS_PREVIEW` | `true` | show OpenCV preview |
| `PS_FPS_LIMIT` | `0` | optional processing cap; 0 means uncapped |

### RTSP URL format (examples only)

`rtsp://username:password@192.168.1.20:554/Streaming/Channels/101`

Different CCTV vendors use different paths; consult the camera/NVR configuration.
Avoid printing the URL to console or committing it to Git.

## Windows PowerShell example

```powershell
Copy-Item .env.example .env
# Edit .env and fill PS_RTSP_URL
$env:PS_SOURCE="rtsp"
$env:PS_RTSP_URL="rtsp://USER:PASS@CAMERA_IP:554/path"
$env:PS_DEVICE="cpu"
python -m vision.runner
```

## CPU and GPU

- `PS_DEVICE=cpu` forces CPU.
- `PS_DEVICE=auto` uses CUDA if PyTorch reports it available, otherwise CPU.
- `PS_DEVICE=cuda:0` forces the first CUDA device (must be supported by installed PyTorch).
- Device selection only affects inference; RTSP capture and rendering are unchanged.

## Milestone 1 validation

- Preview opens and draws boxes around persons.
- Overlay reports inference FPS, inference latency in ms, RTSP ingest FPS and person count.
- Stream disconnect triggers reconnect attempts with exponential backoff.
- Pipeline does not accumulate frames; latest frame overwrites old frames.
- Press Q or ESC to stop.

**Caveat:** OpenCV timeout properties depend on backend/build; a native RTSP read can still stall in some environments. A hard guarantee against blocked native reads requires supervising the capture process externally in a later milestone.


## Milestone 2 — Person Tracking

Runner uses Ultralytics persistent `model.track()` with `bytetrack.yaml`. Each tracked person has a track ID, confidence, and short center-point trail. Preview shows current tracked persons and unique IDs seen during this process.

- `PS_TRACKER=bytetrack.yaml` selects tracker config.
- `PS_TRAIL_LENGTH=20` controls recent trail points.
- IDs are local to this camera/process; they are not identity recognition or cross-camera identity.
- IDs can change after long occlusion, tracker reset, or stream restart.
- This milestone does not yet calculate in/out counting, occupancy, dwell, or multi-camera matching.


## Milestone 2.1 — Tracking Stabilization

This milestone adds a PeopleSense ByteTrack profile and clearer live diagnostics.
The tracker receives detections at `PS_TRACK_CONF` (default `0.10`) so ByteTrack can
use weaker detections for matching; this is separate from the detector-only confidence
setting. Start with the supplied tracker profile and tune only after testing the same
recorded CCTV clip.

| Variable | Default | Description |
|---|---:|---|
| `PS_TRACKER` | `vision/tracking/bytetrack_peoplesense.yaml` | Tracker settings file |
| `PS_TRACK_CONF` | `0.10` | Minimum confidence passed into tracking |
| `track_buffer` in tracker YAML | `60` | Number of frames ByteTrack keeps a lost track available for matching |

The preview distinguishes people tracked now, detections in the current frame, new IDs
created in the current frame, recently lost IDs (an estimate), and IDs created during
the session. Session IDs are diagnostics, **not visitor counts**. Tracking stability must
be checked with the actual camera/video; this package has not been live-benchmarked.
