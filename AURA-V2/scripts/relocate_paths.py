"""After copying the project, point stored evidence-frame paths at THIS project's data folder."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import config, db

rows = db.rows("SELECT id, evidence FROM events WHERE evidence IS NOT NULL")
moved = 0
for r in rows:
    new = str(config.EVIDENCE_DIR / Path(r["evidence"]).name)
    if new != r["evidence"]:
        db.execute("UPDATE events SET evidence=? WHERE id=?", (new, r["id"]))
        moved += 1
missing = sum(not Path(str(config.EVIDENCE_DIR / Path(r["evidence"]).name)).exists() for r in rows)
print(f"evidence paths: {len(rows)} total, {moved} relocated to {config.EVIDENCE_DIR}, {missing} files missing")
