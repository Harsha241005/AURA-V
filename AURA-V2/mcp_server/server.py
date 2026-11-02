"""AURA-V MCP tool server: gives agents standard access to visual evidence, history, policies and alerts.

Run:  python -m mcp_server.server            (streamable HTTP at http://127.0.0.1:8100/mcp)
      python -m mcp_server.server --sse      (SSE at http://127.0.0.1:8100/sse, for older Langflow builds)
"""
import json
import sys
import time
from functools import wraps

from mcp.server import MCPServer

from core import config, db, llm

mcp = MCPServer(
    name="aura-v-tools",
    instructions="Tools for investigating visual incidents detected by AURA-V cameras. "
                 "Always cite event ids or frame indices returned by these tools as evidence.",
)


def logged(fn):
    """Record every tool call so evaluation can measure MCP tool usage."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        result = fn(*args, **kwargs)
        db.log_tool_call(fn.__name__, kwargs or list(args), result)
        return result
    return wrapper


def _incident(incident_id):
    found = db.rows("SELECT * FROM incidents WHERE id=?", (incident_id,))
    if not found:
        raise ValueError(f"Incident {incident_id} not found")
    inc = found[0]
    inc["signals"] = json.loads(inc["signals"] or "{}")
    return inc


@mcp.tool()
@logged
def get_incident(incident_id: int) -> dict:
    """Get an incident's type, status, source camera, time span, peak confidence and CV signals."""
    inc = _incident(incident_id)
    counts = db.rows("SELECT cls, COUNT(*) n, MAX(conf) max_conf FROM events WHERE incident_id=? GROUP BY cls",
                     (incident_id,))
    inc["detections_by_class"] = counts
    inc.pop("report", None)
    return inc


@mcp.tool()
@logged
def get_events(incident_id: int, cls: str = "", limit: int = 30) -> list[dict]:
    """List detection events (frame index, class, confidence, track id, bbox) for an incident, optionally one class.
    When there are more than `limit` events they are sampled evenly across the whole incident (first and last kept)."""
    sql = "SELECT id, frame_idx, cls, conf, track_id, bbox FROM events WHERE incident_id=?"
    params = [incident_id]
    if cls:
        sql += " AND cls=?"
        params.append(cls)
    all_rows = db.rows(sql + " ORDER BY frame_idx", tuple(params))
    if len(all_rows) <= limit:
        return all_rows
    step = (len(all_rows) - 1) / max(1, limit - 1)
    return [all_rows[round(i * step)] for i in range(limit)]


@mcp.tool()
@logged
def get_evidence_frames(incident_id: int, max_frames: int = 4) -> list[dict]:
    """Get the saved evidence frames (highest-confidence first) with event id, frame index, class, file path and
    visibility: frame resolution, detected box size in pixels and the share of the frame the box covers."""
    frames = db.rows(
        "SELECT id event_id, frame_idx, cls, ROUND(conf,3) conf, bbox, evidence path FROM events "
        "WHERE incident_id=? AND evidence IS NOT NULL ORDER BY conf DESC LIMIT ?",
        (incident_id, max_frames),
    )
    import cv2
    for f in frames:
        x1, y1, x2, y2 = json.loads(f.pop("bbox"))
        img = cv2.imread(f["path"])
        h, w = img.shape[:2] if img is not None else (0, 0)
        bw, bh = round(x2 - x1), round(y2 - y1)
        f["frame_wh"] = f"{w}x{h}"
        f["box_wh"] = f"{bw}x{bh}"
        f["box_area_pct"] = round(100 * bw * bh / (w * h), 2) if w and h else None
    return frames


@mcp.tool()
@logged
def check_persistence(incident_id: int, cls: str, window: int = 10) -> dict:
    """How persistently the class was detected: over the whole incident, in the best `window` consecutive
    processed frames, and in the last `window` frames (the tail can be after the event ended).
    For 'fall' both detector boxes and pose-based 'person down' signals count."""
    classes = ("fall", "pose_down") if cls == "fall" else (cls,)
    all_frames = [r["frame_idx"] for r in db.rows(
        "SELECT DISTINCT frame_idx FROM events WHERE incident_id=? ORDER BY frame_idx", (incident_id,))]
    if not all_frames:
        return {"cls": cls, "overall_ratio": 0.0, "best_window": "0/0", "last_window": "0/0"}
    marks = ",".join("?" * len(classes))
    hit = {r["frame_idx"] for r in db.rows(
        f"SELECT DISTINCT frame_idx FROM events WHERE incident_id=? AND cls IN ({marks})", (incident_id, *classes))}
    flags = [f in hit for f in all_frames]
    w = min(window, len(flags))
    best_i = max(range(len(flags) - w + 1), key=lambda i: sum(flags[i:i + w]))
    return {
        "cls": cls, "classes_counted": list(classes),
        "overall": f"{sum(flags)}/{len(flags)} processed frames", "overall_ratio": round(sum(flags) / len(flags), 2),
        "best_window": f"{sum(flags[best_i:best_i + w])}/{w} (frames {all_frames[best_i]}-{all_frames[best_i + w - 1]})",
        "last_window": f"{sum(flags[-w:])}/{w} (frames {all_frames[-w]}-{all_frames[-1]})",
        "note": "the last window can fall after the event ended; judge persistence by overall and best_window",
    }


@mcp.tool()
@logged
def get_track_history(incident_id: int, track_id: int) -> dict:
    """Get one tracked object's trajectory (centre points over frames) and its average speed in pixels/frame."""
    pts = db.rows("SELECT frame_idx, cls, bbox FROM events WHERE incident_id=? AND track_id=? ORDER BY frame_idx",
                  (incident_id, track_id))
    path = []
    for p in pts:
        x1, y1, x2, y2 = json.loads(p["bbox"])
        path.append({"frame": p["frame_idx"], "cx": round((x1 + x2) / 2), "cy": round((y1 + y2) / 2),
                     "w": round(x2 - x1), "h": round(y2 - y1)})
    speed = 0.0
    if len(path) > 1:
        dist = sum(((b["cx"] - a["cx"]) ** 2 + (b["cy"] - a["cy"]) ** 2) ** 0.5 for a, b in zip(path, path[1:]))
        speed = round(dist / max(1, path[-1]["frame"] - path[0]["frame"]), 2)
    return {"track_id": track_id, "points": path[-20:], "n_points": len(path), "avg_speed_px_per_frame": speed}


@mcp.tool()
@logged
def crowd_density(incident_id: int) -> dict:
    """Count people seen per frame during the incident and say whether the crowd grew or shrank."""
    per_frame = db.rows("SELECT frame_idx, COUNT(*) n FROM events WHERE incident_id=? AND cls='person' "
                        "GROUP BY frame_idx ORDER BY frame_idx", (incident_id,))
    counts = [r["n"] for r in per_frame]
    if not counts:
        return {"people_max": 0, "people_start": 0, "people_end": 0, "trend": "no people detected"}
    k = max(1, len(counts) // 4)
    start, end = sum(counts[:k]) / k, sum(counts[-k:]) / k
    trend = "increasing" if end > start * 1.3 else "decreasing (people moving away)" if end < start * 0.7 else "stable"
    return {"people_max": max(counts), "people_start": round(start, 1), "people_end": round(end, 1), "trend": trend}


@mcp.tool()
@logged
def vlm_describe(incident_id: int, question: str) -> dict:
    """Ask a vision-language model (NVIDIA Cosmos Reason, Gemini backup) a question about the incident's evidence frames."""
    frames = get_evidence_frames.__wrapped__(incident_id, 3)
    llm.CURRENT_INCIDENT = incident_id
    answer = llm.vlm([f["path"] for f in frames], question)
    return {"question": question, "answer": answer, "frames_used": [f["event_id"] for f in frames],
            "model": llm.USAGE[-1]["model"] if llm.USAGE else None}


@mcp.tool()
@logged
def query_past_incidents(incident_type: str, limit: int = 5) -> list[dict]:
    """Find previous investigated incidents of the same type with their final severity, for comparison."""
    return db.rows("SELECT id, type, source, severity, opened_ts, peak_conf FROM incidents "
                   "WHERE type=? AND severity IS NOT NULL ORDER BY opened_ts DESC LIMIT ?", (incident_type, limit))


@mcp.tool()
@logged
def get_policy(incident_type: str) -> dict:
    """Get the safety policy (default severity, escalation rules, required actions, alert channel) for an incident type."""
    policies = json.loads(config.POLICIES_PATH.read_text(encoding="utf-8"))
    return {"policy": policies.get(incident_type, {}), "general": policies["general"]}


@mcp.tool()
@logged
def create_alert(incident_id: int, level: str, channel: str, text: str) -> dict:
    """Raise an alert for an incident. level: low | medium | high | critical | needs_human_review."""
    alert_id = db.execute("INSERT INTO alerts (incident_id, ts, level, channel, text) VALUES (?,?,?,?,?)",
                          (incident_id, time.time(), level, channel, text))
    return {"alert_id": alert_id, "status": "sent", "level": level, "channel": channel}


if __name__ == "__main__":
    if "--sse" in sys.argv:
        mcp.run("sse", host=config.MCP_HOST, port=config.MCP_PORT)
    else:
        mcp.run("streamable-http", host=config.MCP_HOST, port=config.MCP_PORT)
