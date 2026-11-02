"""Explore Langflow component templates: Agent provider options and the MCP Tools component."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from core import config

H = {"x-api-key": config.LANGFLOW_API_KEY}
allc = httpx.get(f"{config.LANGFLOW_URL}/api/v1/all", headers=H, timeout=60).json()
print("categories:", len(allc))

for cat, comps in allc.items():
    for name, comp in comps.items():
        if "mcp" in name.lower() or "mcp" in str(comp.get("display_name", "")).lower():
            t = comp.get("template", {})
            print(f"\nMCP candidate: {cat}/{name} | {comp.get('display_name')}")
            for k, v in t.items():
                if isinstance(v, dict) and k not in ("code", "_type"):
                    print(f"   {k}: type={v.get('type')} value={str(v.get('value'))[:80]!r} options={str(v.get('options'))[:120]}")
            print("   outputs:", [(o.get("name"), o.get("types")) for o in comp.get("outputs", [])])

agent = None
for cat, comps in allc.items():
    if "Agent" in comps and comps["Agent"].get("display_name") == "Agent":
        agent = comps["Agent"]
        print(f"\nAgent in category {cat}")
t = agent["template"]
for k in ("agent_llm", "model", "model_name", "api_key", "base_url", "openai_api_base", "system_prompt", "tools", "max_iterations"):
    if k in t:
        v = t[k]
        print(f"   {k}: type={v.get('type')} value={str(v.get('value'))[:80]!r} options={str(v.get('options'))[:300]}")
print("   all agent fields:", [k for k, v in t.items() if isinstance(v, dict)])
Path(config.DATA_DIR / "langflow_all.json").write_text(json.dumps(allc), encoding="utf-8")
