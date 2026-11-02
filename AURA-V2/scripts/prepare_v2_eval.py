"""Prepare AURA-V2's evaluation: keep the copied CV results (Part A, incidents, evidence) but clear every agent
result inherited from V1, so `python -m eval.run_eval --resume` re-runs all agent investigations with V2's agents."""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import db

RES = ROOT / "eval" / "results"
for name in ("progress_partB.jsonl", "agent_eval.csv", "agent_eval_summary.csv"):
    (RES / name).unlink(missing_ok=True)
shutil.rmtree(RES / "runs", ignore_errors=True)
for table in ("messages", "alerts", "tool_calls", "llm_usage"):
    db.execute(f"DELETE FROM {table}")
db.execute("UPDATE incidents SET team=NULL, severity=NULL, report=NULL, "
           "status=CASE WHEN status IN ('investigating','investigated') THEN 'closed' ELSE status END")
n_inc = db.rows("SELECT COUNT(*) n FROM incidents")[0]["n"]
n_a = len((RES / "progress_partA.jsonl").read_text(encoding="utf-8").splitlines())
print(f"kept: {n_a} clip results (Part A), {n_inc} incidents with evidence | cleared: all V1 agent results")
