"""Wipe incidents, events, messages, alerts and evidence frames (use before a clean demo run)."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import config, db

for table in ("events", "incidents", "messages", "tool_calls", "alerts", "llm_usage"):
    db.execute(f"DELETE FROM {table}")
    db.execute("DELETE FROM sqlite_sequence WHERE name=?", (table,))
shutil.rmtree(config.EVIDENCE_DIR, ignore_errors=True)
config.EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
print("database and evidence folder reset")
