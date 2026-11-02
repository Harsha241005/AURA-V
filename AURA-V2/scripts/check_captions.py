"""Test scene captioning: one blocking caption, then the dashboard's Describe button and live captions headlessly."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2
from streamlit.testing.v1 import AppTest

from cv.captioner import LiveCaptioner, describe

cap = cv2.VideoCapture(str(ROOT / "eval/clips/commons/2ES6_car_crash.webm"))
cap.set(cv2.CAP_PROP_POS_FRAMES, 150)  # ~6 s: the moment the car hits the train
ok, frame = cap.read()
r = describe(frame, 6.0)
print(f"describe(): {r['latency_s']}s via {r['model']}\n   {r['text']}")

lc = LiveCaptioner(every_s=0)
print("live submit accepted:", lc.maybe_submit(frame, 6.0), "| second submit while busy:", lc.maybe_submit(frame, 6.1))
while lc.busy:
    time.sleep(0.2)
print("live caption:", lc.history[0]["text"][:120])

at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=180)
at.run()
src = next(s for s in at.selectbox if s.label == "Source")
src.set_value(next(o for o in src.options if "Fire" in o))
at.run()
next(b for b in at.button if "Describe" in b.label).click()
at.run()
print("app exceptions:", [e.value for e in at.exception] or "none")
print("app caption:", [m.value[:160] for m in at.markdown if m.value.startswith("🗣️")][:1])
