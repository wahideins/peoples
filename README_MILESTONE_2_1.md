# PeopleSense Milestone 2.1 — Tracker Stabilization

## Included
- Configurable ByteTrack baseline YAML
- Adapter `StableByteTrack` that returns person-only track observations
- Diagnostics separating currently tracked objects, IDs created this frame, IDs generated over session, and tracks absent from the previous frame
- Session-generated ID count is explicitly diagnostic, **not visitor count**

## Important integration note
This is an integration patch, not a replacement for the Milestone 2 application. The prior M2 ZIP/source was not present in this working session, so the patch cannot safely rewrite `runner.py` or guess its structure.

## Apply
1. Copy `vision/tracking/bytetrack_stable.py` into the existing M2 project.
2. Copy `vision/tracking/diagnostics_overlay.py`.
3. Copy `config/bytetrack_people.yaml`.
4. Keep one detector/model and one `StableByteTrack` object alive for the camera stream. Do not instantiate it per frame.
5. Replace the M2 tracker update call with:
   ```python
   tracks, stats = stable_tracker.update(frame)
   ```
6. Draw each `tracks` observation using `track.xyxy` and label `ID {track.track_id} | {track.confidence:.2f}`.
7. Add diagnostic overlay with `diagnostics_lines(stats, stable_tracker.diagnostics.last_update_ms)`.
8. Do not use `ids_generated_session` as a people counter. Actual entry/exit count must be based on line-crossing events in a later milestone.

## Baseline tuning
These settings are starting values, not universal best settings:
- `track_high_thresh=0.45`
- `track_low_thresh=0.10`
- `new_track_thresh=0.50`
- `track_buffer=60`
- `match_thresh=0.80`
- `fuse_score=true`

`track_buffer` is a number of frames, so its time duration depends on the processing FPS. A longer buffer can preserve IDs through brief detection loss, but may also retain stale tracks longer.

## Configuration warning
The adapter generates the tracker YAML at initialization from `PS_TRACK_*` environment variables. The `.env.milestone21.example` values are read when the process starts (ensure your `.env` loader runs before creating `StableByteTrack`).

## Validate
Syntax-check:
```bash
python -m compileall vision
```
Install dependencies compatible with your existing M2 environment (Ultralytics, OpenCV, NumPy). Run with the camera and compare diagnostics for several clips. Live-camera performance has not been tested in this environment.
