"""Turns per-frame detections into incidents.

Lifecycle:  (nothing) -> open -> ready -> investigating -> closed
  open   : a family is present in >= OPEN_K of the last WINDOW processed frames
  ready  : enough evidence collected (READY_EVIDENCE frames or READY_FRAMES frames since open);
           the orchestrator picks up 'ready' incidents and starts the agent team
  closed : family absent for CLOSE_AFTER processed frames

Families fuse related signals into one incident:
  fire     <- fire + smoke boxes (type is 'smoke' until flames are seen, then upgraded to 'fire')
  fall     <- detector 'fall' boxes OR pose-based 'person down' signals
  gun, knife, accident <- their own detector class
"""
import json
import time
from collections import deque

import cv2

from core import config, db

WINDOW = 10
OPEN_K = 4
READY_EVIDENCE = 3
READY_FRAMES = 20
CLOSE_AFTER = 40
EVIDENCE_EVERY = 5
MAX_EVIDENCE = 8
POSE_DOWN_MIN = 6          # processed frames a person must stay down to count as a fall signal
CLASS_CONF = {"gun": 0.45, "knife": 0.45, "fire": 0.35, "smoke": 0.35, "fall": 0.4, "accident": 0.4}

FAMILY_OF = {"fire": "fire", "smoke": "fire", "fall": "fall", "gun": "gun", "knife": "knife", "accident": "accident"}
FAMILIES = ("fire", "fall", "gun", "knife", "accident")

COLORS = {"fire": (0, 69, 255), "smoke": (160, 160, 160), "fall": (255, 0, 255), "gun": (0, 0, 255),
          "knife": (0, 140, 255), "accident": (0, 215, 255), "person": (90, 200, 90)}


def annotate(frame, dets, people=(), fall_signals=(), banner=None):
    img = frame.copy()
    down_ids = {s["track_id"] for s in fall_signals}
    for p in people:
        x1, y1, x2, y2 = map(int, p.bbox)
        color = COLORS["fall"] if p.track_id in down_ids else COLORS["person"]
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 1)
        tag = f"person#{p.track_id}" + (" DOWN" if p.track_id in down_ids else "")
        cv2.putText(img, tag, (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
    for d in dets:
        x1, y1, x2, y2 = map(int, d.bbox)
        color = COLORS.get(d.cls, (255, 255, 255))
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        label = f"{d.cls} {d.conf:.2f}" + (f" #{d.track_id}" if d.track_id is not None else "")
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(img, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
        cv2.putText(img, label, (x1 + 2, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    if banner:
        cv2.rectangle(img, (0, 0), (img.shape[1], 26), (0, 0, 180), -1)
        cv2.putText(img, banner, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    return img


class _Open:
    def __init__(self, incident_id, family, itype, frame_idx):
        self.id = incident_id
        self.family = family
        self.type = itype
        self.status = "open"
        self.opened_frame = frame_idx
        self.last_seen = frame_idx
        self.evidence = 0
        self.last_evidence = -10 ** 9
        self.peak_conf = 0.0
        self.pose = {"max_down_frames": 0, "sudden": False}
        self.classes = set()
        self.type_history = [itype]


class IncidentManager:
    def __init__(self, source):
        self.source = source
        self.window = deque(maxlen=WINDOW)   # per processed frame: {family: [dets]}, people, fall_signals, frame_idx
        self.open = {}                       # family -> _Open

    # ------------------------------------------------------------ main entry
    def update(self, frame_idx, frame, dets, people, fall_signals):
        """Feed one processed frame. Returns (annotated_frame, list of change dicts)."""
        dets = [d for d in dets if d.conf >= CLASS_CONF.get(d.cls, config.DETECT_CONF)]
        by_family = {f: [] for f in FAMILIES}
        for d in dets:
            by_family[FAMILY_OF[d.cls]].append(d)
        pose_falls = [s for s in fall_signals if s["down_frames"] >= POSE_DOWN_MIN]
        self.window.append({"frame_idx": frame_idx, "fam": by_family, "people": people, "falls": pose_falls})

        changes = []
        for fam in FAMILIES:
            present = [w for w in self.window if w["fam"][fam] or (fam == "fall" and w["falls"])]
            inc = self.open.get(fam)
            if inc is None and len(present) >= OPEN_K:
                inc = self._open_incident(fam, frame_idx)
                changes.append({"event": "opened", "incident_id": inc.id, "type": inc.type})
            if inc is None:
                continue

            here = by_family[fam] or (fam == "fall" and pose_falls)
            if here:
                inc.last_seen = frame_idx
                self._record(inc, frame_idx, frame, by_family[fam], people, pose_falls if fam == "fall" else [])
                changes += self._maybe_upgrade(inc, by_family[fam])

            if inc.status == "open" and (inc.evidence >= READY_EVIDENCE or frame_idx - inc.opened_frame >= READY_FRAMES):
                inc.status = "ready"
                self._save_signals(inc, present_ratio=len(present) / len(self.window))
                db.execute("UPDATE incidents SET status='ready' WHERE id=?", (inc.id,))
                changes.append({"event": "ready", "incident_id": inc.id, "type": inc.type})

            if frame_idx - inc.last_seen >= CLOSE_AFTER:
                self._close(inc)
                changes.append({"event": "closed", "incident_id": inc.id, "type": inc.type})

        banner = None
        if self.open:
            banner = "INCIDENT: " + ", ".join(f"#{i.id} {i.type.upper()} ({i.status})" for i in self.open.values())
        return annotate(frame, dets, people, fall_signals, banner), changes

    def close_all(self):
        for inc in list(self.open.values()):
            self._close(inc)

    # ------------------------------------------------------------ internals
    def _open_incident(self, fam, frame_idx):
        itype = fam
        if fam == "fire":
            n_fire = sum(1 for w in self.window for d in w["fam"]["fire"] if d.cls == "fire")
            itype = "fire" if n_fire else "smoke"
        iid = db.execute("INSERT INTO incidents (type, status, source, opened_ts, first_frame, last_frame, peak_conf, signals) "
                         "VALUES (?,?,?,?,?,?,?,?)", (itype, "open", self.source, time.time(), frame_idx, frame_idx, 0, "{}"))
        inc = _Open(iid, fam, itype, frame_idx)
        self.open[fam] = inc
        # back-fill the trigger window so evidence from before the incident opened is kept
        for w in list(self.window)[:-1]:
            if w["fam"][fam] or (fam == "fall" and w["falls"]):
                self._record(inc, w["frame_idx"], None, w["fam"][fam], w["people"], w["falls"] if fam == "fall" else [])
        return inc

    def _record(self, inc, frame_idx, frame, dets, people, pose_falls):
        now = time.time()
        evidence_path = None
        if frame is not None and inc.evidence < MAX_EVIDENCE and frame_idx - inc.last_evidence >= EVIDENCE_EVERY:
            config.EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            evidence_path = str(config.EVIDENCE_DIR / f"inc{inc.id}_f{frame_idx}.jpg")
            cv2.imwrite(evidence_path, annotate(frame, dets, people, pose_falls), [cv2.IMWRITE_JPEG_QUALITY, 85])
            inc.evidence += 1
            inc.last_evidence = frame_idx

        rows = []
        best = max(dets, key=lambda d: d.conf) if dets else None
        for d in dets:
            rows.append((now, self.source, frame_idx, d.cls, d.conf, d.track_id, json.dumps(d.bbox),
                         evidence_path if d is best else None, inc.id))
            inc.peak_conf = max(inc.peak_conf, d.conf)
            inc.classes.add(d.cls)
        for s in pose_falls:  # confidence = the pose model's person confidence (was 0.0, which read as "no evidence")
            rows.append((now, self.source, frame_idx, "pose_down", s.get("conf", 0.5), s["track_id"], json.dumps(s["bbox"]),
                         evidence_path if best is None else None, inc.id))
            inc.pose["max_down_frames"] = max(inc.pose["max_down_frames"], s["down_frames"])
            inc.pose["sudden"] = inc.pose["sudden"] or s["sudden"]
            inc.classes.add("pose_down")
        for p in people[:15]:
            rows.append((now, self.source, frame_idx, "person", p.conf, p.track_id, json.dumps(p.bbox), None, inc.id))
        if rows:
            db.executemany("INSERT INTO events (ts, source, frame_idx, cls, conf, track_id, bbox, evidence, incident_id) "
                           "VALUES (?,?,?,?,?,?,?,?,?)", rows)
        db.execute("UPDATE incidents SET last_frame=?, peak_conf=? WHERE id=?", (frame_idx, inc.peak_conf, inc.id))

    def _maybe_upgrade(self, inc, dets):
        if inc.family == "fire" and inc.type == "smoke" and any(d.cls == "fire" for d in dets):
            inc.type = "fire"
            inc.type_history.append("fire")
            db.execute("UPDATE incidents SET type='fire' WHERE id=?", (inc.id,))
            return [{"event": "upgraded", "incident_id": inc.id, "type": "fire", "from": "smoke"}]
        return []

    def _save_signals(self, inc, present_ratio=None):
        signals = {
            "family": inc.family, "classes_seen": sorted(inc.classes), "type_history": inc.type_history,
            "peak_conf": round(inc.peak_conf, 3), "evidence_frames": inc.evidence,
            "frames_open": inc.last_seen - inc.opened_frame,
        }
        if present_ratio is not None:
            signals["trigger_persistence"] = round(present_ratio, 2)
        if inc.family == "fall":
            signals["pose_fall"] = inc.pose
        db.execute("UPDATE incidents SET signals=? WHERE id=?", (json.dumps(signals), inc.id))

    def _close(self, inc):
        self._save_signals(inc)
        db.execute("UPDATE incidents SET status=CASE WHEN status IN ('open','ready') THEN 'closed' ELSE status END, "
                   "closed_ts=? WHERE id=?", (time.time(), inc.id))
        self.open.pop(inc.family, None)
