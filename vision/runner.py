"""Milestone 2 FPS/frame-pipeline diagnostic runner."""
import logging, time
from collections import defaultdict, deque
import cv2
from .config import Config, TRACKER_CONFIG, TRAIL_LENGTH
from .sources.rtsp_source import RTSPSource
from .sources.file_source import FileSource
from .detection.factory import create_detector
from .tracking.bytetrack import ByteTrack
from .utils.metrics import PipelineMetrics

def _draw(frame,tracks,metrics,source_fps,backend,seen_count,trails):
    for t in tracks:
        x1,y1,x2,y2=t.xyxy; color=(50,230,80)
        cv2.rectangle(frame,(x1,y1),(x2,y2),color,2)
        cv2.putText(frame,f"ID {t.track_id} | {t.confidence:.2f}",(x1,max(20,y1-8)),cv2.FONT_HERSHEY_SIMPLEX,.55,color,2)
        center=((x1+x2)//2,(y1+y2)//2); trails[t.track_id].append(center)
        pts=list(trails[t.track_id])
        for a,b in zip(pts,pts[1:]): cv2.line(frame,a,b,color,2)
    lines=[
      "PeopleSense | Milestone 2 - FPS diagnostics",
      f"Detector: {backend} + ByteTrack",
      f"RTSP ingest FPS: {source_fps:.2f}",
      f"Inference FPS: {metrics.inference.fps:.2f}",
      f"YOLO + Tracker: {metrics.inference_ms:.1f} ms",
      f"Capture -> inference: {metrics.capture_age_ms:.1f} ms",
      f"Tracked persons now: {len(tracks)}",
      f"IDs generated (diagnostic): {seen_count}",
    ]
    for i,txt in enumerate(lines):
        y=26+i*24
        cv2.putText(frame,txt,(14,y),cv2.FONT_HERSHEY_SIMPLEX,.58,(0,0,0),3,cv2.LINE_AA)
        cv2.putText(frame,txt,(14,y),cv2.FONT_HERSHEY_SIMPLEX,.58,(255,255,255),1,cv2.LINE_AA)
    return frame

def main():
    cfg=Config()
    logging.basicConfig(level=getattr(logging,cfg.log_level.upper(),logging.INFO),format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if cfg.source.lower()=="file": source=FileSource(cfg.file_path)
    elif cfg.source.lower()=="rtsp": source=RTSPSource(cfg.rtsp_url,cfg.reconnect_delay,cfg.max_reconnect_delay)
    else: raise ValueError("PS_SOURCE must be 'rtsp' or 'file'")
    detector=create_detector(cfg); tracker=ByteTrack(detector,TRACKER_CONFIG); source.start()
    metrics=PipelineMetrics(window_seconds=2.0); seen=set(); trails=defaultdict(lambda:deque(maxlen=max(1,TRAIL_LENGTH)))
    print("Preview active. Press Q or ESC to quit.")
    try:
      while True:
        packet=source.read_latest()
        if packet is None: time.sleep(.002); continue
        metrics.capture_tick()
        start=time.perf_counter()
        tracks=tracker.update(packet.image)
        elapsed=(time.perf_counter()-start)*1000.0
        metrics.inference_tick(packet,elapsed)
        seen.update(t.track_id for t in tracks)
        rendered=_draw(packet.image,tracks,metrics,packet.source_fps,detector.backend_name,len(seen),trails)
        if cfg.preview:
          cv2.imshow("PeopleSense Milestone 2 - FPS diagnostics",rendered); key=cv2.waitKey(1)&0xFF
          if key in (ord('q'),27): break
        if cfg.stream_fps_limit>0:
          time.sleep(max(0,(1.0/cfg.stream_fps_limit)-elapsed/1000.0))
    except KeyboardInterrupt: pass
    finally:
      source.stop(); tracker.reset(); cv2.destroyAllWindows()
      print(f"Stopped. IDs generated (diagnostic only): {len(seen)}")
if __name__=="__main__": main()
