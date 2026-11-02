"""Headless test of the Live tab: play the fire clip (auto-investigate off) and report what rendered."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=300)
at.run()
src = next(s for s in at.selectbox if s.label == "Source")
fire = next(o for o in src.options if "Fire" in o)
src.set_value(fire)
next(t for t in at.toggle if t.label == "Auto-investigate").set_value(False)
at.run()
next(b for b in at.button if "Start" in b.label).click()
at.run()
print("exceptions:", [e.value for e in at.exception] or "none")
print("success boxes:", [s.value[:80] for s in at.success])
print("captions:", [c.value for c in at.caption if c.value.startswith("frame")][:1])
print("incident log:", [m.value[:120] for m in at.markdown if "#" in m.value and ("opened" in m.value or "ready" in m.value)][:2])
