"""Dry run: which files a GitHub upload of Projects/ would include and exclude (nothing is uploaded)."""
import fnmatch
from collections import defaultdict
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2]
EXCLUDE = [  # (pattern on the path relative to Projects, reason)
    ("*/.venv/*", "Python environment - recreated with pip install -r requirements.txt"),
    ("*__pycache__*", "Python cache"), ("*.pyc", "Python cache"),
    ("*/.env", "SECRET - contains API keys"),
    ("*/data/aura.db*", "local database (run data, rebuilt automatically)"),
    ("*/data/evidence/*", "hundreds of generated evidence JPEGs"),
    ("*/data/captions/*", "generated caption images"),
    ("*/data/*.log", "service logs"),
    ("*/data/langflow_all.json", "dump of Langflow's component catalogue (not needed)"),
    ("*/eval/clips/*.mp4", "third-party videos (licences unknown; some > 100 MB GitHub limit)"),
    ("*/eval/clips/*.webm", "third-party videos (licences unknown; some > 100 MB GitHub limit)"),
    ("*/eval/clips/*.ogv", "third-party videos (licences unknown)"),
    ("aura_v_y11s_800_e100_best.pt", "duplicate of AURA-V*/models/aura_v_y11s_800_e100_best.pt"),
]
inc, exc = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
big = []
for p in PROJ.rglob("*"):
    if not p.is_file() or ".git" in p.parts:
        continue
    rel = p.relative_to(PROJ).as_posix()
    reason = next((r for pat, r in EXCLUDE if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch("x/" + rel, pat)), None)
    top = rel.split("/")[0] + ("/" + rel.split("/")[1] if "/" in rel and rel.split("/")[1] in
                               ("models", "eval", "data", "docs", "langflow", "scripts", ".venv") else "")
    size = p.stat().st_size
    if reason:
        exc[reason][0] += 1
        exc[reason][1] += size
    else:
        inc[top][0] += 1
        inc[top][1] += size
        if size > 20e6:
            big.append((rel, size))
print("WOULD UPLOAD (grouped):")
for k in sorted(inc):
    print(f"  {k:<44} {inc[k][0]:>4} files  {inc[k][1] / 1e6:8.1f} MB")
print(f"  {'TOTAL':<44} {sum(v[0] for v in inc.values()):>4} files  {sum(v[1] for v in inc.values()) / 1e6:8.1f} MB")
print("\nLARGEST FILES INCLUDED (> 20 MB):", [(n, round(s / 1e6, 1)) for n, s in big] or "none")
print("\nWOULD NOT UPLOAD:")
for k, (n, s) in exc.items():
    print(f"  {n:>5} files {s / 1e6:8.1f} MB   {k}")
