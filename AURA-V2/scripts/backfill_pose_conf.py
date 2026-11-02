"""One-off fix: pose-based fall events were stored with confidence 0.0; copy the matching person detection's confidence."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import db

db.execute("""
UPDATE events SET conf = COALESCE((
    SELECT p.conf FROM events p
    WHERE p.incident_id = events.incident_id AND p.frame_idx = events.frame_idx
      AND p.track_id = events.track_id AND p.cls = 'person' LIMIT 1), 0.5)
WHERE cls = 'pose_down' AND conf = 0.0
""")
left = db.rows("SELECT COUNT(*) n FROM events WHERE cls='pose_down' AND conf=0.0")[0]["n"]
fixed = db.rows("SELECT COUNT(*) n, ROUND(AVG(conf),2) avg FROM events WHERE cls='pose_down'")[0]
print(f"pose_down events: {fixed['n']} (avg conf {fixed['avg']}), still at 0.0: {left}")
