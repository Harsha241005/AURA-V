"""Try candidate LLM/VLM models once each and report whether they answer and how fast."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ultralytics.utils import ASSETS

from core import config, llm

IMG = str(ASSETS / "bus.jpg")
NIM_LLMS = ["nvidia/nemotron-3-super-120b-a12b", "nvidia/nemotron-3.5-lightning-30b-a3b",
            "nvidia/nemotron-nano-3-30b-a3b", "nvidia/llama-3.1-nemotron-70b-instruct"]
NIM_VLMS = ["nvidia/cosmos-reason2-8b", "nvidia/nemotron-3.5-super-vl-120b-a12b", "meta/llama-3.2-90b-vision-instruct"]
GEMINI = ["gemini-3.8-flash", "gemini-flash-latest"]
JSON_TASK = 'Return JSON {"incident":"fire","severity":"high"} exactly, nothing else.'


def run(label, fn):
    t = time.perf_counter()
    try:
        out = llm._strip_think(fn()).replace("\n", " ")
        print(f"OK   {label:<48} {time.perf_counter() - t:5.1f}s  {out[:90]}")
    except Exception as e:
        print(f"FAIL {label:<48} {time.perf_counter() - t:5.1f}s  {str(e)[:110]}")


for m in NIM_LLMS:
    config.NIM_LLM_MODEL = m
    run(m, lambda: llm._chat_nim("You output only JSON.", JSON_TASK, 0))
for m in NIM_VLMS:
    config.NIM_VLM_MODEL = m
    run(m + " [vision]", lambda: llm._vlm_nim([IMG], "In one sentence, what is in this image?"))
for m in GEMINI:
    config.GEMINI_MODEL = m
    run(m, lambda: llm._chat_gemini("You output only JSON.", JSON_TASK, 0))
    run(m + " [vision]", lambda: llm._vlm_gemini([IMG], "In one sentence, what is in this image?"))
