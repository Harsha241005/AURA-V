"""Plot the detector's real training history (stored inside the checkpoint) -> docs/img/training_*.png"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DOCS = Path(__file__).resolve().parent
r = json.loads((DOCS / "checkpoint_record.json").read_text(encoding="utf-8"))["train_results"]
ep = r["epoch"]
best = max(range(len(ep)), key=r["metrics/mAP50-95(B)"].__getitem__)
plt.rcParams.update({"font.family": "Arial", "font.size": 9})


def mark(ax):
    ax.axvline(ep[best], color="#888", ls="--", lw=0.8)
    ax.text(ep[best] + 0.8, ax.get_ylim()[0] + 0.03 * (ax.get_ylim()[1] - ax.get_ylim()[0]),
            f"best epoch {int(ep[best])}", fontsize=7.5, color="#555")


fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.1))
ax = axes[0]
ax.plot(ep, r["metrics/mAP50(B)"], label="mAP@50", color="#1F3A5F")
ax.plot(ep, r["metrics/mAP50-95(B)"], label="mAP@50-95", color="#2A7F8F")
ax.set(xlabel="epoch", ylabel="validation score", title="Validation mAP per epoch")
ax.legend(frameon=False)
mark(ax)
ax = axes[1]
ax.plot(ep, r["metrics/precision(B)"], label="precision", color="#E39B3A")
ax.plot(ep, r["metrics/recall(B)"], label="recall", color="#8E44AD")
ax.set(xlabel="epoch", title="Validation precision and recall")
ax.legend(frameon=False)
mark(ax)
for a in axes:
    a.grid(alpha=0.25)
    a.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(DOCS / "img" / "training_metrics.png", dpi=180)

fig, axes = plt.subplots(1, 3, figsize=(9.2, 2.8))
for ax, name in zip(axes, ("box", "cls", "dfl")):
    ax.plot(ep, r[f"train/{name}_loss"], label="train", color="#1F3A5F")
    ax.plot(ep, r[f"val/{name}_loss"], label="validation", color="#C0392B")
    ax.set(xlabel="epoch", title=f"{name} loss")
    ax.grid(alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)
    mark(ax)
axes[0].legend(frameon=False)
fig.tight_layout()
fig.savefig(DOCS / "img" / "training_losses.png", dpi=180)
print(f"saved; best epoch {int(ep[best])} of {len(ep)}")
