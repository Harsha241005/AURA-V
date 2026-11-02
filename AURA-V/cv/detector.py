"""Incident detector (fine-tuned YOLO11s, OpenVINO on CPU) with ByteTrack, plus YOLO11n-pose for people."""
from dataclasses import dataclass, field

import numpy as np
from ultralytics import YOLO

from core import config


@dataclass
class Detection:
    cls: str
    conf: float
    bbox: list            # [x1, y1, x2, y2] in pixels
    track_id: int | None = None
    keypoints: np.ndarray | None = field(default=None, repr=False)  # (17, 3) for people


class Detector:
    def __init__(self, use_openvino=True, with_pose=True):
        weights = config.DETECTOR_OV if use_openvino and config.DETECTOR_OV.exists() else config.DETECTOR_PT
        self.model = YOLO(str(weights), task="detect")
        self.names = self.model.names
        pose_weights = config.POSE_OV if use_openvino and config.POSE_OV.exists() else config.POSE_PT
        self.pose = YOLO(str(pose_weights), task="pose") if with_pose and pose_weights.exists() else None
        self._calls = 0
        self._last_people = []

    def __call__(self, frame):
        """Return (incident detections, person detections) for one BGR frame, with persistent track ids."""
        res = self.model.track(frame, imgsz=config.DETECT_IMGSZ, conf=config.DETECT_CONF,
                               persist=True, tracker="bytetrack.yaml", verbose=False)[0]
        incidents = self._parse(res, self.names)

        self._calls += 1
        if self.pose is not None and self._calls % config.POSE_EVERY:
            return incidents, self._last_people

        people = []
        if self.pose is not None:
            pres = self.pose.track(frame, imgsz=640, conf=0.4, classes=[0], persist=True,
                                   tracker="bytetrack.yaml", verbose=False)[0]
            people = self._parse(pres, {0: "person"})
            if pres.keypoints is not None and len(people):
                kpts = pres.keypoints.data.cpu().numpy()
                for det, k in zip(people, kpts):
                    det.keypoints = k
        self._last_people = people
        return incidents, people

    @staticmethod
    def _parse(res, names):
        out = []
        if res.boxes is None or len(res.boxes) == 0:
            return out
        boxes = res.boxes
        ids = boxes.id.int().tolist() if boxes.id is not None else [None] * len(boxes)
        for xyxy, c, k, tid in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.int().tolist(), ids):
            out.append(Detection(cls=names[k], conf=round(float(c), 3), bbox=[round(v, 1) for v in xyxy], track_id=tid))
        return out
