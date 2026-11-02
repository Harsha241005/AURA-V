"""Test the V2 fallback chain: primary NIM LLM, backup NIM LLM, and the NIM VLM."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ultralytics.utils import ASSETS

from core import config, llm

TASK = 'Return {"ok": true}'
t = time.perf_counter()
out = llm.chat("You output only JSON.", TASK).strip()
print(f"chain : {out[:40]}  {time.perf_counter() - t:.1f}s via {llm.USAGE[-1]['model']}")
t = time.perf_counter()
out = llm._strip_think(llm._chat_nim("You output only JSON.", TASK, 0, config.NIM_BACKUP_LLM_MODEL)).strip()
print(f"backup: {out[:40]}  {time.perf_counter() - t:.1f}s via {config.NIM_BACKUP_LLM_MODEL}")
t = time.perf_counter()
out = llm.vlm([str(ASSETS / "bus.jpg")], "One sentence: what is in this image?")
print(f"vlm   : {out[:70]}  {time.perf_counter() - t:.1f}s via {llm.USAGE[-1]['model']}")
