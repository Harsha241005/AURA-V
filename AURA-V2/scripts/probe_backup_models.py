"""Find a second NIM model (same free key) to use as backup when the primary is slow; Gemini's free tier is 20 req/day."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ultralytics.utils import ASSETS

from core import llm

c = llm._nim_client()
TASK = 'Return JSON {"incident":"fire","severity":"high"} exactly, nothing else.'
LLMS = ["openai/gpt-oss-20b", "z-ai/glm-5.3-flash", "deepseek-ai/deepseek-v4.1-flash", "minimaxai/minimax-m3.1-flash",
        "mistralai/mistral-large-4-1t-a52b"]
VLMS = ["meta/llama-3.2-90b-vision-instruct", "google/gemma-4-31b-it", "meta/llama-3.2-11b-vision-instruct"]

for m in LLMS:
    t = time.perf_counter()
    try:
        r = c.chat.completions.create(model=m, temperature=0, max_tokens=800,
                                      messages=[{"role": "system", "content": "You output only JSON."}, {"role": "user", "content": TASK}])
        out = llm._strip_think(r.choices[0].message.content or "")
        print(f"LLM OK   {m:<40} {time.perf_counter() - t:5.1f}s  {out[:60]!r}")
    except Exception as e:
        print(f"LLM FAIL {m:<40} {time.perf_counter() - t:5.1f}s  {str(e)[:70]}")

img = f"data:image/jpeg;base64,{llm._image_b64(str(ASSETS / 'bus.jpg'))}"
for m in VLMS:
    t = time.perf_counter()
    try:
        r = c.chat.completions.create(model=m, temperature=0, max_tokens=600, messages=[{"role": "user", "content": [
            {"type": "text", "text": "In one sentence, what is in this image?"}, {"type": "image_url", "image_url": {"url": img}}]}])
        out = llm._strip_think(r.choices[0].message.content or "")
        print(f"VLM OK   {m:<40} {time.perf_counter() - t:5.1f}s  {out[:60]!r}")
    except Exception as e:
        print(f"VLM FAIL {m:<40} {time.perf_counter() - t:5.1f}s  {str(e)[:70]}")
