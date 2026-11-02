"""Dump everything the detector checkpoint records about its training (the only training record in the repo)."""
import json
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
ckpt = torch.load(ROOT / "models" / "aura_v_y11s_800_e100_best.pt", map_location="cpu", weights_only=False)
out = {k: v for k, v in ckpt.items() if k not in ("model", "ema", "optimizer")}
print("top-level keys:", sorted(ckpt.keys()))
print("date:", ckpt.get("date"), "| version:", ckpt.get("version"), "| epoch:", ckpt.get("epoch"),
      "| best_fitness:", ckpt.get("best_fitness"))
print("names:", ckpt["model"].names if hasattr(ckpt.get("model"), "names") else None)
print("\ntrain_args:")
for k, v in (ckpt.get("train_args") or {}).items():
    print(f"  {k} = {v!r}")
print("\ntrain_metrics:", ckpt.get("train_metrics"))
res = ckpt.get("train_results") or {}
print("\ntrain_results keys:", list(res.keys()))
n = len(res.get("epoch", []))
print("epochs recorded:", n)
if n:
    for k, v in res.items():
        print(f"  {k}: first={v[0]!r} last={v[-1]!r}")
Path(ROOT / "docs" / "checkpoint_record.json").write_text(json.dumps(
    {"date": str(ckpt.get("date")), "version": ckpt.get("version"), "train_args": {k: str(v) for k, v in (ckpt.get("train_args") or {}).items()},
     "train_metrics": ckpt.get("train_metrics"), "train_results": {k: list(map(float, v)) for k, v in res.items()}},
    indent=1), encoding="utf-8")
print("\nsaved docs/checkpoint_record.json")
