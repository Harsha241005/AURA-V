"""Duration, resolution and fps of every evaluation clip, plus estimated processing time."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIPS = ROOT / "eval" / "clips"
import cv2

total = 0
for p in sorted(CLIPS.rglob("*")):
    if p.suffix.lower() not in (".mp4", ".webm", ".avi", ".mov", ".mkv"):
        continue
    c = cv2.VideoCapture(str(p))
    fps, n = c.get(cv2.CAP_PROP_FPS) or 25, c.get(cv2.CAP_PROP_FRAME_COUNT)
    w, h = int(c.get(3)), int(c.get(4))
    dur = n / fps if n > 0 else -1
    est = (n / 2) / 8 if n > 0 else -1  # stride 2 at ~8 processed FPS
    total += max(0, est)
    print(f"{p.relative_to(CLIPS).as_posix():<42} {dur:7.1f}s  {w}x{h} @{fps:.0f}fps  est {est:6.0f}s")
print(f"\nestimated CV time for all clips: {total / 60:.1f} min")
