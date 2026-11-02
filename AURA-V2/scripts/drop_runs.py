"""Remove specific (clip, mode) results from the Part B checkpoint so `run_eval --resume` re-runs only those.
Usage: python scripts/drop_runs.py fall_1:single fall_1:dynamic ...   (clip name substring : mode)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "eval" / "results" / "progress_partB.jsonl"
targets = [a.split(":") for a in sys.argv[1:]]
keep, dropped = [], []
for line in path.read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if any(name in r["clip"] and r["mode"] == mode for name, mode in targets):
        dropped.append(f"{r['clip'].split('/')[-1]} [{r['mode']}]")
    else:
        keep.append(line)
path.write_text("\n".join(keep) + "\n", encoding="utf-8")
print(f"dropped {len(dropped)}: {', '.join(dropped)} | kept {len(keep)}")
