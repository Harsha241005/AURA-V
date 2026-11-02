"""Which saved V2 runs would the updated reality-check rules / guardrail change? (decides what must be re-run)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents import reality_check as rc
from core import db

RES = ROOT / "eval" / "results"
for line in (RES / "progress_partB.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    run = RES / "runs" / f"inc{r['incident']}_{r['mode']}.json"
    if not run.exists():
        continue
    data = json.loads(run.read_text(encoding="utf-8"))
    itype = db.rows("SELECT type FROM incidents WHERE id=?", (r["incident"],))[0]["type"]
    ver = data.get("verification") or ({"verdict": data["decision"].get("verdict"), "confidence": 1.0}
                                       if r["mode"] == "single" else None)
    _, _, d = rc.check_decision(itype, data["decision"], ver)
    guard = r["mode"] == "dynamic" and data.get("verification") is None and r["alert_level"] in ("medium", "high", "critical")
    if d.get("alert_level") != r["alert_level"] or guard:
        why = "guardrail would recruit verification" if guard else f"alert {r['alert_level']} -> {d['alert_level']}"
        print(f"{r['clip'].split('/')[-1]:<14} [{r['mode']}] {why}")
