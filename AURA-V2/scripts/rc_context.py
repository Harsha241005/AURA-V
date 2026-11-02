"""Show the sentence around each flagged logic/number claim, to judge true vs false positives."""
import json
import re
from pathlib import Path

RUNS = Path(__file__).resolve().parents[1] / "eval" / "results" / "runs"
for f in sorted(RUNS.glob("*.json")):
    data = json.loads(f.read_text(encoding="utf-8"))
    report = data.get("report", "")
    if "### Reality check" not in report:
        continue
    flagged = re.findall(r'- \*\*\w+\*\* \((logic|number)\): "(.*?)"', report.split("### Reality check")[-1])
    if not flagged:
        continue
    blob = json.dumps({k: data.get(k) for k in ("outputs", "verification", "decision")}, ensure_ascii=False)
    for kind, claim in flagged:
        i = blob.find(claim)
        ctx = blob[max(0, i - 90): i + len(claim) + 60].replace("\\n", " ") if i >= 0 else "(context not found)"
        print(f"{f.stem:<16} {kind:<7} ...{ctx}...")
