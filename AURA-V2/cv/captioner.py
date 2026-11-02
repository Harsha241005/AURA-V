"""Scene captioning with the vision-language model (NVIDIA Nemotron VL, Gemini backup).

describe(frame)      -> one caption, blocking (for the "Describe scene" button)
LiveCaptioner        -> captions a frame every few seconds in a background thread, so video never pauses
"""
import threading
import time
from collections import deque

import cv2

from core import config, llm

PROMPT = ("You are looking at one frame from a CCTV camera. In 1-2 short sentences, describe the scene: "
          "the place, people and what they are doing, notable objects, and anything unsafe "
          "(fire, smoke, weapons, a person who has fallen, a vehicle accident). Be factual; do not guess.")
CAPTION_DIR = config.DATA_DIR / "captions"


def describe(frame, video_time_s=None):
    """Caption one BGR frame. Returns {"text", "video_time_s", "latency_s", "model", "image"}."""
    CAPTION_DIR.mkdir(parents=True, exist_ok=True)
    path = CAPTION_DIR / f"cap_{int(time.time() * 1000)}.jpg"
    h, w = frame.shape[:2]
    scale = 960 / max(h, w)
    img = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1 else frame
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    start = time.perf_counter()
    try:
        text = llm.vlm([str(path)], PROMPT).strip()
    except Exception as e:
        text = f"(caption unavailable: {str(e)[:80]})"
    return {"text": text, "video_time_s": video_time_s, "latency_s": round(time.perf_counter() - start, 1),
            "model": llm.USAGE[-1]["model"] if llm.USAGE else None, "image": str(path)}


class LiveCaptioner:
    """Non-blocking: submit frames as they play; at most one caption request runs at a time."""

    def __init__(self, every_s=8.0, keep=6):
        self.every_s = every_s
        self.history = deque(maxlen=keep)
        self._busy = False
        self._last = 0.0
        self._lock = threading.Lock()

    def maybe_submit(self, frame, video_time_s=None):
        with self._lock:
            if self._busy or time.time() - self._last < self.every_s:
                return False
            self._busy, self._last = True, time.time()
        threading.Thread(target=self._work, args=(frame.copy(), video_time_s), daemon=True).start()
        return True

    def _work(self, frame, video_time_s):
        try:
            self.history.appendleft(describe(frame, video_time_s))
        finally:
            self._busy = False

    @property
    def busy(self):
        return self._busy
