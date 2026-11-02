"""Pose-based fall check: a second, independent signal next to the detector's 'fall' class.

A person counts as 'down' when the torso is close to horizontal or the body box is much wider
than tall. A fall is 'sudden' when the same track was upright shortly before going down.
"""
import math
from collections import defaultdict, deque

# COCO keypoint indices
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP = 5, 6, 11, 12
KP_MIN_CONF = 0.3


def torso_angle(kpts):
    """Angle of the shoulder-centre -> hip-centre line from vertical, in degrees (None if not visible)."""
    if kpts is None:
        return None
    pts = kpts[[L_SHOULDER, R_SHOULDER, L_HIP, R_HIP]]
    if (pts[:, 2] < KP_MIN_CONF).any():
        return None
    sx, sy = pts[:2, :2].mean(axis=0)
    hx, hy = pts[2:, :2].mean(axis=0)
    return math.degrees(math.atan2(abs(hx - sx), abs(hy - sy) + 1e-6))


def is_down(det):
    x1, y1, x2, y2 = det.bbox
    aspect = (x2 - x1) / max(1.0, y2 - y1)
    angle = torso_angle(det.keypoints)
    return (angle is not None and angle > 60) or aspect > 1.3, angle, round(aspect, 2)


class FallMonitor:
    """Tracks each person's posture over time and reports pose-based fall evidence."""

    def __init__(self, history=45):
        self.hist = defaultdict(lambda: deque(maxlen=history))  # track_id -> deque of (frame_idx, down)

    def update(self, frame_idx, people):
        """Return a list of fall signals for people who are currently down."""
        signals = []
        for p in people:
            if p.track_id is None:
                continue
            down, angle, aspect = is_down(p)
            h = self.hist[p.track_id]
            h.append((frame_idx, down))
            if not down:
                continue
            down_run = 0
            for _, d in reversed(h):
                if not d:
                    break
                down_run += 1
            was_upright = any(not d for _, d in list(h)[:-down_run])
            signals.append({
                "track_id": p.track_id, "bbox": p.bbox, "conf": p.conf,
                "torso_angle": None if angle is None else round(angle, 1),
                "aspect": aspect, "down_frames": down_run, "sudden": was_upright,
            })
        return signals
