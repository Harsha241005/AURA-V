"""Runs one agent turn, either as a Langflow flow ("AURA-V <Role>") or directly against the LLM.

Both backends use the same prompt files in prompts/, so switching AGENT_BACKEND never changes agent behaviour.
If Langflow fails (not running, flow missing, bad output) the call falls back to direct and says so.
"""
import json
from functools import lru_cache

import httpx

from core import config, llm

ROLES = ("team_former", "analysis", "evidence", "risk", "verification", "response", "report", "single_agent")
FLOW_NAME = {r: f"{config.FLOW_PREFIX} " + r.replace("_", " ").title() for r in ROLES}


@lru_cache(maxsize=None)
def system_prompt(role):
    body = (config.PROMPTS_DIR / f"{role}.md").read_text(encoding="utf-8")
    if role != "report":
        body += "\n\n" + (config.PROMPTS_DIR / "_rules.md").read_text(encoding="utf-8")
    return body


def _headers():
    return {"x-api-key": config.LANGFLOW_API_KEY}


@lru_cache(maxsize=1)
def langflow_flows():
    """{flow name: flow id} for flows visible to the API key."""
    r = httpx.get(f"{config.LANGFLOW_URL}/api/v1/flows/", params={"get_all": "true", "remove_example_flows": "true"},
                  headers=_headers(), timeout=15)
    r.raise_for_status()
    return {f["name"]: f["id"] for f in r.json()}


def _run_langflow(role, user_text):
    flow_id = langflow_flows().get(FLOW_NAME[role])
    if not flow_id:
        raise RuntimeError(f"Langflow flow '{FLOW_NAME[role]}' not found")
    r = httpx.post(f"{config.LANGFLOW_URL}/api/v1/run/{flow_id}", params={"stream": "false"}, headers=_headers(),
                   json={"input_value": user_text, "input_type": "chat", "output_type": "chat"}, timeout=180)
    r.raise_for_status()
    data = r.json()
    try:
        return data["outputs"][0]["outputs"][0]["results"]["message"]["text"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"Unexpected Langflow response: {json.dumps(data)[:300]}")


def run_agent(role, payload, as_json=True, backend=None):
    """Run one agent turn. payload is a dict (sent as JSON). Returns (output, backend_used)."""
    backend = backend or config.AGENT_BACKEND
    user_text = json.dumps(payload, default=str, ensure_ascii=False)
    used = "direct"
    text = None
    if backend == "langflow":
        try:
            text, used = _run_langflow(role, user_text), "langflow"
        except Exception as e:
            used = f"direct (langflow failed: {str(e)[:80]})"
    if text is None:
        system = system_prompt(role)
        if as_json:
            system += "\n\nReply with ONE valid JSON object only. No markdown fences."
        # V2: the verifier is deterministic, so the same evidence always gets the same verdict
        text = llm.chat(system, user_text, temperature=0.0 if role == "verification" else 0.2)
    if not as_json:
        return text.strip(), used
    try:
        return llm.parse_json(text), used
    except Exception:
        pass
    try:  # one repair attempt, always direct; ask for a shorter object in case the reply was truncated
        fixed = llm.chat("Convert the user's text into ONE valid, complete JSON object with the same keys. "
                         "Shorten long strings so it stays under 400 words. Output only JSON.", text)
        return llm.parse_json(fixed), used + "+repaired"
    except Exception:
        # never let one malformed reply crash the team: pass the raw text on, flagged
        return {"summary": text[:600], "parse_error": True, "asks": []}, used + "+unparsed"
