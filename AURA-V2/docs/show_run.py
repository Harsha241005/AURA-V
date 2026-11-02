"""Print the real message trace of one saved investigation:  python docs/show_run.py fall_2 dynamic"""
import json
import sys
from pathlib import Path

RES = Path(__file__).resolve().parents[1] / "eval" / "results"
clip, mode = sys.argv[1], sys.argv[2]
a = [json.loads(l) for l in (RES / "progress_partA.jsonl").read_text(encoding="utf-8").splitlines()]
inc = next(r for r in a if clip in r["clip"])
print("incidents opened:", inc["incidents"], "| main incident:", inc["main_incident"])
r = json.loads((RES / "runs" / f"inc{inc['main_incident']}_{mode}.json").read_text(encoding="utf-8"))
print("team:", r["team"], "| verdict:", r["verdict"], "| alert:", r["alert_level"])
print("metrics:", r["metrics"])
for m in r["messages"]:
    print(f"{m['sender']:>16} -> {m['receiver']:<14} [{m['kind']}] {m['text'][:260]}")
print("\nverification:", json.dumps(r.get("verification"), indent=1)[:1500])
print("\nreport (first 1500 chars):\n", r["report"][:1500])
