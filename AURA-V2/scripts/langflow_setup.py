"""Clone the hand-built 'AURA-V Agent Template' flow into one Langflow flow per agent role.

Only the Agent component's system prompt changes per role (taken from prompts/), so model, API key and the
MCP Tools connection configured once in the template are shared by every agent. Re-run any time prompts change.
Also exports every AURA-V flow to langflow/*.json as a backup.

Usage:  python scripts/langflow_setup.py [--test]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from agents.backends import FLOW_NAME, ROLES, langflow_flows, run_agent, system_prompt
from core import config

TEMPLATE = "AURA-V Agent Template"
H = {"x-api-key": config.LANGFLOW_API_KEY}
API = f"{config.LANGFLOW_URL}/api/v1"
EXPORT_DIR = config.ROOT / "langflow"


def get_flow(flow_id):
    r = httpx.get(f"{API}/flows/{flow_id}", headers=H, timeout=30)
    r.raise_for_status()
    return r.json()


def agent_nodes(data):
    return [n for n in data.get("nodes", []) if n.get("data", {}).get("type") == "Agent"]


def main(test=False):
    flows = langflow_flows()
    if TEMPLATE not in flows:
        sys.exit(f"Flow '{TEMPLATE}' not found in Langflow. Build it first (see README, 'Langflow setup').")
    template = get_flow(flows[TEMPLATE])
    data = template["data"]
    agents = agent_nodes(data)
    if len(agents) != 1:
        sys.exit(f"Template must contain exactly one Agent component (found {len(agents)}).")
    has_mcp = any("mcp" in str(n.get("data", {}).get("type", "")).lower() for n in data.get("nodes", []))
    print(f"template ok: 1 Agent, MCP Tools component: {'yes' if has_mcp else 'NO (agents will rely on pre-fetched tool results)'}")

    EXPORT_DIR.mkdir(exist_ok=True)
    for role in ROLES:
        # V2 runs its own MCP server: point the cloned flows' MCP Tools at this project's port
        role_data = json.loads(json.dumps(data).replace("127.0.0.1:8100/", f"127.0.0.1:{config.MCP_PORT}/")
                                                .replace("localhost:8100/", f"localhost:{config.MCP_PORT}/"))
        prompt = system_prompt(role)
        if role != "report":
            prompt += "\n\nReply with ONE valid JSON object only. No markdown fences."
        agent_nodes(role_data)[0]["data"]["node"]["template"]["system_prompt"]["value"] = prompt
        body = {"name": FLOW_NAME[role], "data": role_data,
                "description": f"AURA-V {role} agent (generated from '{TEMPLATE}' by scripts/langflow_setup.py)"}
        if FLOW_NAME[role] in flows:
            r = httpx.patch(f"{API}/flows/{flows[FLOW_NAME[role]]}", headers=H, json=body, timeout=30)
            action = "updated"
        else:
            r = httpx.post(f"{API}/flows/", headers=H, json=body, timeout=30)
            action = "created"
        r.raise_for_status()
        flow = r.json()
        (EXPORT_DIR / f"{role}.json").write_text(json.dumps(flow, indent=2), encoding="utf-8")
        print(f"  {action:<8} {FLOW_NAME[role]:<28} id={flow['id']}")
    langflow_flows.cache_clear()

    if test:
        print("\ntesting one agent through Langflow ...")
        out, used = run_agent("risk", {"incident": {"id": 0, "type": "fire", "peak_conf": 0.9},
                                       "your_question": "How severe is a fire with 3 people nearby?",
                                       "tool_results": {}}, backend="langflow")
        print("backend used:", used)
        print(json.dumps(out, indent=2)[:600])


if __name__ == "__main__":
    main(test="--test" in sys.argv)
