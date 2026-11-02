"""List models available to the configured NIM and Gemini keys."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import llm

ids = sorted(m.id for m in llm._nim_client().models.list().data)
print("NIM:", len(ids))
for i in ids:
    print("  ", i)

print("\nGemini (generateContent):")
for m in llm._gemini_client().models.list():
    actions = getattr(m, "supported_actions", None) or []
    if "generateContent" in actions and "flash" in m.name:
        print("  ", m.name)
