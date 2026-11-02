"""List every team run where Verification refuted a REAL incident, with its stated reason and the clip resolution."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2

RES = ROOT / "eval" / "results"
clips = {json.loads(l)["main_incident"]: json.loads(l) for l in (RES / "progress_partA.jsonl").read_text(encoding="utf-8").splitlines()}

for line in (RES / "progress_partB.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if r.get("mode") == "single" or not r.get("is_real") or r.get("verdict") not in ("refuted", "uncertain"):
        continue
    run = RES / "runs" / f"inc{r['incident']}_{r['mode']}.json"
    if not run.exists():
        continue
    v = (json.loads(run.read_text(encoding="utf-8")).get("verification") or {})
    cap = cv2.VideoCapture(str(ROOT / "eval" / "clips" / r["clip"]))
    res = f"{int(cap.get(3))}x{int(cap.get(4))}"
    inc_type = clips.get(r["incident"], {}).get("incidents", "")[:30]
    print(f"\n{r['clip'].split('/')[-1]} [{r['mode']}] {res} -> {r['verdict']} ({v.get('confidence')}) | incidents: {inc_type}")
    print("   alt:", (v.get("alternative_explanation") or "-")[:160])
    print("   why:", "; ".join(v.get("reasons", [])[:2])[:240])
