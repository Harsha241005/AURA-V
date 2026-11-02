"""Print the components (and key settings) inside each Langflow flow."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from agents.backends import langflow_flows
from core import config

H = {"x-api-key": config.LANGFLOW_API_KEY}
KEYS = ("agent_llm", "model_name", "base_url", "mcp_server", "system_prompt")

for name, fid in langflow_flows().items():
    f = httpx.get(f"{config.LANGFLOW_URL}/api/v1/flows/{fid}", headers=H, timeout=15).json()
    data = f.get("data") or {}
    nodes, edges = data.get("nodes", []), data.get("edges", [])
    print(f"== {name} | updated {str(f.get('updated_at', ''))[:19]} | {len(nodes)} nodes, {len(edges)} edges")
    for n in nodes:
        d = n.get("data", {})
        t = d.get("node", {}).get("template", {})
        info = [f"{k}={str(t[k].get('value'))[:50]!r}" for k in KEYS if isinstance(t.get(k), dict)]
        print("   ", d.get("type"), "|", d.get("node", {}).get("display_name"), "|", ", ".join(info))
    for e in edges:
        print("    edge:", e.get("source", "")[:24], "->", e.get("target", "")[:24])
