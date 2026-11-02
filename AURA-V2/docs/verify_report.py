"""Check that key numbers in AURA-V_Report.pdf match their source files, and find pages for a visual check."""
import csv
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

V2 = Path(__file__).resolve().parents[1]
PDF = V2.parent / "AURA-V_Report.pdf"
pages = [p.extract_text() or "" for p in PdfReader(str(PDF)).pages]
text = re.sub(r"\s+", " ", " ".join(pages))
print(f"pages: {len(pages)}")


def rcsv(p):
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


ck = json.loads((V2 / "docs/checkpoint_record.json").read_text(encoding="utf-8"))
tm, ta, tr = ck["train_metrics"], ck["train_args"], ck["train_results"]
best = max(range(len(tr["epoch"])), key=tr["metrics/mAP50-95(B)"].__getitem__)
v1 = {r["mode"]: r for r in rcsv(V2.parent / "AURA-V/eval/results/agent_eval_summary.csv")}
v2 = {r["mode"]: r for r in rcsv(V2 / "eval/results/agent_eval_summary.csv")}
cvs = rcsv(V2 / "eval/results/incident_eval_summary.csv")[0]
checks = [
    ("precision", f"{tm['metrics/precision(B)']:.4f}", "checkpoint train_metrics"),
    ("recall", f"{tm['metrics/recall(B)']:.4f}", "checkpoint train_metrics"),
    ("mAP50", f"{tm['metrics/mAP50(B)']:.4f}", "checkpoint train_metrics"),
    ("mAP50-95", f"{tm['metrics/mAP50-95(B)']:.4f}", "checkpoint train_metrics"),
    ("best epoch", f"best epoch {int(tr['epoch'][best])}", "checkpoint train_results"),
    ("epochs run", f"It ran {len(tr['epoch'])} of 100", "checkpoint train_results"),
    ("training hours", f"{tr['time'][-1] / 3600:.2f} hours", "checkpoint train_results"),
    ("batch", f"batch {ta['batch']}", "checkpoint train_args (cheat sheet)"),
    ("optimizer", ta["optimizer"], "checkpoint train_args"),
    ("CV detection rate", f"{float(cvs['detection_rate']) * 100:.0f}%", "incident_eval_summary.csv"),
    ("wrong-type incidents", f"{cvs['wrong_type_incidents']} wrong-type", "incident_eval_summary.csv"),
    ("mean fps", f"average {cvs['mean_fps']} FPS", "incident_eval_summary.csv"),
] + [(f"V1 {m} accuracy", f"{float(v1[m]['accuracy']):.2f}", "AURA-V agent_eval_summary.csv") for m in v1] + \
    [(f"V2 {m} accuracy", f"{float(v2[m]['accuracy']):.2f}", "AURA-V2 agent_eval_summary.csv") for m in v2] + \
    [(f"V2 {m} tokens", f"{float(v2[m]['total_tokens']) / 1000:.1f}k", "AURA-V2 agent_eval_summary.csv") for m in v2]
bad = 0
for name, val, src in checks:
    ok = val in text
    bad += not ok
    print(f"  {'OK  ' if ok else 'MISS'} {name:<22} {val:<22} <- {src}")
for r in rcsv(V2 / "eval/results/incident_eval.csv"):
    row = f"{r['clip'].split('/')[-1]}"
    if row not in text:
        bad += 1
        print("  MISS clip row", row)
print(f"\n{len(checks)} value checks + clip rows; problems: {bad}")
for kw in sys.argv[1:]:
    print(f"'{kw}' on pages:", [i + 1 for i, p in enumerate(pages) if kw in p])
