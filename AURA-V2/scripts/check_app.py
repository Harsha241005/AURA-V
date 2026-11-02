"""Headless smoke test of the Streamlit dashboard: renders every tab and reports exceptions."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest

at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60)
at.run()
print("exceptions:", [e.value for e in at.exception] or "none")
print("tabs:", [t.label for t in at.tabs])
print("selectboxes:", [s.label for s in at.selectbox])
print("markdown blocks:", len(at.markdown), "| chat messages:", len(at.chat_message))
