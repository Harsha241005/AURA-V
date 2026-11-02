"""Video -> detections -> tracks -> incidents. Used by the Streamlit app, the evaluator and the CLI.

CLI:  python -m cv.pipeline --source eval/clips/fire_1.mp4 [--stride 2] [--show]
      python -m cv.pipeline --source 0 --show          (webcam)
"""
import argparse
import time
from pathlib import Path

import cv2

from cv.detector import Detector
from cv.incident_manager import IncidentManager
from cv.pose_fall import FallMonitor


class Pipeline:
    def __init__(self, source, stride=1, detector=None):
        self.is_webcam = str(source).isdigit()
        self.source = int(source) if self.is_webcam else str(source)
        self.name = f"webcam-{source}" if self.is_webcam else Path(str(source)).name
        self.stride = max(1, stride)
        self.detector = detector or Detector()
        self.falls = FallMonitor()
        self.incidents = IncidentManager(self.name)
        self.stopped = False

    def frames(self):
        """Yield one dict per processed frame: annotated image, detections, incident changes, speed."""
        cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW) if self.is_webcam else cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video source {self.source!r}")
        fps_src = cap.get(cv2.CAP_PROP_FPS) or 25
        frame_idx, t_last = -1, time.perf_counter()
        try:
            while not self.stopped:
                ok, frame = cap.read()
                if not ok:
                    break
                frame_idx += 1
                if frame_idx % self.stride:
                    continue
                dets, people = self.detector(frame)
                fall_signals = self.falls.update(frame_idx, people)
                annotated, changes = self.incidents.update(frame_idx, frame, dets, people, fall_signals)
                now = time.perf_counter()
                yield {
                    "frame": annotated, "raw": frame, "frame_idx": frame_idx, "video_time_s": round(frame_idx / fps_src, 2),
                    "detections": dets, "people": len(people), "fall_signals": fall_signals,
                    "changes": changes, "fps": round(1 / max(1e-6, now - t_last), 1),
                    "open_incidents": {f: (i.id, i.type, i.status) for f, i in self.incidents.open.items()},
                }
                t_last = now
        finally:
            cap.release()
            self.incidents.close_all()

    def stop(self):
        self.stopped = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()

    pipe = Pipeline(args.source, stride=args.stride)
    n, t0 = 0, time.perf_counter()
    for out in pipe.frames():
        n += 1
        for c in out["changes"]:
            print(f"[{out['video_time_s']:7.2f}s] {c}")
        if args.show:
            cv2.imshow("AURA-V", out["frame"])
            if cv2.waitKey(1) & 0xFF == ord("q"):
                pipe.stop()
    print(f"processed {n} frames in {time.perf_counter() - t0:.1f}s")
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
