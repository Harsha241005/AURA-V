"""Count which kinds of issues the reality check actually caught in the saved V2 evaluation runs."""
import collections
import json
import re
from pathlib import Path

RUNS = Path(__file__).resolve().parents[1] / "eval" / "results" / "runs"
counts, examples = collections.Counter(), {}
for f in RUNS.glob("*.json"):
    report = json.loads(f.read_text(encoding="utf-8")).get("report", "")
    if "### Reality check" not in report:
        continue
    for m in re.finditer(r'- \*\*(\w+)\*\* \((\w+)\): "(.*?)" - (.*)', report.split("### Reality check")[-1]):
        counts[m.group(2)] += 1
        examples.setdefault(m.group(2), []).append((m.group(1), m.group(3), m.group(4)[:90]))
print(dict(counts))
for kind, ex in examples.items():
    print(f"\n{kind}:")
    for e in ex[:3]:
        print("  ", e)
