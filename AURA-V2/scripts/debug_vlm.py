"""Why does the VLM sometimes return an empty answer? Call it raw on an evidence frame and inspect the response."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import config, db, llm

path = db.rows("SELECT evidence FROM events WHERE incident_id=? AND evidence IS NOT NULL ORDER BY conf DESC LIMIT 1",
               (int(sys.argv[1]) if len(sys.argv) > 1 else 44,))[0]["evidence"]
q = ("Is a person holding a REAL firearm in these frames? Could it be a phone, tool, toy, camera or another object? "
     "Is it pointed at anyone? Also say how clearly you can see the relevant object.")
content = [{"type": "text", "text": q},
           {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{llm._image_b64(path)}"}}]
for max_tokens in (800, 2500):
    r = llm._nim_client().chat.completions.create(model=config.NIM_VLM_MODEL, temperature=0.0, max_tokens=max_tokens,
                                                  messages=[{"role": "user", "content": content}])
    ch = r.choices[0]
    raw = ch.message.content or ""
    extra = getattr(ch.message, "reasoning_content", None) or (ch.message.model_extra or {}).get("reasoning_content")
    print(f"max_tokens={max_tokens}: finish={ch.finish_reason} completion_tokens={r.usage.completion_tokens} "
          f"raw_len={len(raw)} has_think={'<think>' in raw} closed_think={'</think>' in raw} "
          f"stripped_len={len(llm._strip_think(raw))} reasoning_field={bool(extra)}")
    print("   answer:", llm._strip_think(raw)[:200].replace("\n", " "))
