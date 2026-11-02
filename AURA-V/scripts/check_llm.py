"""Check the NVIDIA NIM and Gemini keys: list usable models, then run one text and one vision call."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ultralytics.utils import ASSETS

from core import config, llm


def check_nim():
    if not config.NVIDIA_API_KEY:
        print("NIM     : no NVIDIA_API_KEY in .env")
        return
    ids = sorted(m.id for m in llm._nim_client().models.list().data)
    print(f"NIM     : key OK, {len(ids)} models available")
    for want in (config.NIM_LLM_MODEL, config.NIM_VLM_MODEL):
        print(f"          {want}: {'available' if want in ids else 'NOT FOUND'}")
    if config.NIM_VLM_MODEL not in ids:
        print("          vision candidates:", [i for i in ids if any(k in i for k in ("cosmos", "vl", "vision"))][:12])
    print("          LLM reply:", llm._chat_nim("You are terse.", "Say 'AURA-V online' and nothing else.", 0).strip())
    print("          VLM reply:", llm._strip_think(llm._vlm_nim([str(ASSETS / "bus.jpg")], "In one sentence, what is in this image?"))[:200])


def check_gemini():
    if not config.GEMINI_API_KEY:
        print("Gemini  : no GEMINI_API_KEY in .env")
        return
    print("Gemini  : LLM reply:", llm._chat_gemini("You are terse.", "Say 'AURA-V backup online' and nothing else.", 0).strip())
    print("          VLM reply:", llm._vlm_gemini([str(ASSETS / "bus.jpg")], "In one sentence, what is in this image?")[:200])


if __name__ == "__main__":
    for fn in (check_nim, check_gemini):
        try:
            fn()
        except Exception as e:
            print(f"{fn.__name__}: FAILED -> {e}")
    for u in llm.USAGE:
        print(u)
