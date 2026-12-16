import logging, time
from collections import defaultdict, deque
import cv2
from .config import Config, TRACKER_CONFIG, TRAIL_LENGTH, TRACK_BUFFER
from .sources.rtsp_source import RTSPSource
from .sources.file_source import FileSource
from .detection.factory import create_detector
from .tracking.bytetrack import ByteTrack
from .utils.metrics import RollingFPS

def _draw(frame, tracks, fps, latency, source_fps, backend, seen_count,
          detection_count, new_count, recently_lost, trails):
    for t in tracks:
        x1,y1,x2,y2=t.xyxy; color=(50,230,80)
        cv2.rectangle(frame,(x1,y1),(x2,y2),color,2)
        cv2.putText(frame,f"ID {t.track_id} | {t.confidence:.2f}",(x1,max(20,y1-8)),cv2.FONT_HERSHEY_SIMPLEX,.55,color,2)
        center=((x1+x2)//2,(y1+y2)//2); trails[t.track_id].append(center)
        pts=list(trails[t.track_id])
        for a,b in zip(pts,pts[1:]): cv2.line(frame,a,b,color,2)
    lines=["PeopleSense | Milestone 2.1 - Tracking Stabilization",f"Detector: {backend} + ByteTrack",
      f"Tracking FPS: {fps:.1f}",f"Tracking latency: {latency:.1f} ms",
      f"Camera FPS: {source_fps:.1f}",f"People tracked now: {len(tracks)}",
      f"Detections this frame: {detection_count}",f"New IDs this frame: {new_count}",
      f"Recently lost (estimate): {recently_lost}",f"IDs created this session (diagnostic): {seen_count}"]
    for i,txt in enumerate(lines):
        y=25+i*23
        cv2.putText(frame,txt,(14,y),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,0,0),3,cv2.LINE_AA)
        cv2.putText(frame,txt,(14,y),cv2.FONT_HERSHEY_SIMPLEX,.55,(255,255,255),1,cv2.LINE_AA)
    return frame

def main():
    cfg=Config()
    logging.basicConfig(level=getattr(logging,cfg.log_level.upper(),logging.INFO),format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if cfg.source.lower()=="file": source=FileSource(cfg.file_path)
    elif cfg.source.lower()=="rtsp": source=RTSPSource(cfg.rtsp_url,cfg.reconnect_delay,cfg.max_reconnect_delay)
    else: raise ValueError("PS_SOURCE must be 'rtsp' or 'file'")
    detector=create_detector(cfg); tracker=ByteTrack(detector,TRACKER_CONFIG); source.start()
    fps_meter=RollingFPS(); latency=0.; source_fps=0.; seen=set(); last_seen={}
    trails=defaultdict(lambda:deque(maxlen=max(1,TRAIL_LENGTH))); frame_index=0
    print("Tracking preview active. Press Q or ESC to quit.")
    try:
      while True:
        packet=source.read_latest()
        if packet is None: time.sleep(.005); continue
        frame_index += 1
        source_fps=packet.source_fps; start=time.perf_counter()
        tracks=tracker.update(packet.image); latency=(time.perf_counter()-start)*1000; fps_meter.tick()
        current_ids={t.track_id for t in tracks}; new_ids=current_ids-seen; seen.update(current_ids)
        for tid in current_ids: last_seen[tid]=frame_index
        recently_lost=sum(1 for tid,last in last_seen.items() if frame_index-last <= TRACK_BUFFER and tid not in current_ids)
        rendered=_draw(packet.image,tracks,fps_meter.fps,latency,source_fps,detector.backend_name,
                       len(seen),tracker.last_detection_count,len(new_ids),recently_lost,trails)
        if cfg.preview:
          cv2.imshow("PeopleSense Milestone 2.1 - Tracking",rendered); key=cv2.waitKey(1)&0xFF
          if key in (ord('q'),27): break
        if cfg.stream_fps_limit>0: time.sleep(max(0,(1.0/cfg.stream_fps_limit)-(latency/1000)))
    except KeyboardInterrupt: pass
    finally:
      source.stop(); tracker.reset(); cv2.destroyAllWindows()
      print(f"Stopped. IDs created this session (diagnostic): {len(seen)}")
if __name__=="__main__": main()
