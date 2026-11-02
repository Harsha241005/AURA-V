"""Verification agent served over the A2A protocol (a2a-sdk, JSON-RPC binding).

Run:   python -m agents.verifier_a2a          -> http://127.0.0.1:9001  (card: /.well-known/agent-card.json)
Other agents call ask_verifier(); if the service is down it verifies in-process and reports the fallback.
"""
import asyncio
import json

from core import config

VERIFIER_URL = f"http://127.0.0.1:{config.A2A_VERIFIER_PORT}"

VISIBILITY_NOTE = (" Also say how clearly you can see the relevant object (clear / small or blurry / not visible). "
                   "If it is too small or unclear to tell, say so instead of guessing.")

SCEPTIC_QUESTIONS = {
    "fire": "Look carefully at these CCTV frames. Is there an UNCONTROLLED fire? Or is it a contained/harmless flame "
            "(fireplace, candle, stove, bonfire pit, reflection, lights)? Where is it, are people near it, is it spreading?",
    "smoke": "Is there real smoke from a fire in these frames, or could it be steam, fog, dust, cooking or exhaust?",
    "gun": "Is a person holding a REAL firearm in these frames? Could it be a phone, tool, toy, camera or another object? "
           "Is it pointed at anyone?",
    "knife": "Is a person holding a knife in these frames? Is it used in a threatening way, or normal use (kitchen, work)? "
             "Could it be another object?",
    "fall": "Has a person fallen and is lying on the ground? Or are they sitting, lying down on purpose (bed, sofa, exercise) "
            "or simply bending? Is anyone helping them?",
    "accident": "Is there a vehicle accident in these frames (collision, visible damage, overturned vehicle, injured person)? "
                "Describe visible damage. If you see no vehicle damage or collision, say so clearly.",
}


def verify(incident_id, claim="", requested_by="orchestrator"):
    """Core verification logic (runs inside the A2A service, or in-process as fallback)."""
    from agents.backends import run_agent
    from agents.mcp_tools import call_tools
    from core import llm

    llm.CURRENT_INCIDENT = incident_id
    inc = call_tools([("incident", "get_incident", {"incident_id": incident_id})])[0]["incident"]
    itype = inc.get("type", "unknown") if isinstance(inc, dict) else "unknown"
    cls = "fall" if itype == "fall" else itype
    tools, transport = call_tools([
        ("frames", "get_evidence_frames", {"incident_id": incident_id, "max_frames": 4}),
        ("persistence", "check_persistence", {"incident_id": incident_id, "cls": cls}),
        ("vlm", "vlm_describe", {"incident_id": incident_id,
                                 "question": SCEPTIC_QUESTIONS.get(itype, "Describe exactly what is happening in these frames.")
                                             + VISIBILITY_NOTE}),
    ])
    payload = {"incident": {k: inc.get(k) for k in ("id", "type", "peak_conf", "signals", "detections_by_class")} if isinstance(inc, dict) else inc,
               "claim_to_verify": claim or f"A {itype} incident is happening.",
               "requested_by": requested_by, "tool_results": tools}
    result, backend = run_agent("verification", payload)
    result["_meta"] = {"backend": backend, "tool_transport": transport,
                       "vlm_model": (tools.get("vlm") or {}).get("model") if isinstance(tools.get("vlm"), dict) else None}
    return result


# ---------------------------------------------------------------- A2A server

def build_app():
    from a2a.helpers.proto_helpers import new_text_message
    from a2a.server.agent_execution import AgentExecutor
    from a2a.server.request_handlers import DefaultRequestHandlerV2
    from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
    from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
    from starlette.applications import Starlette

    card = AgentCard(
        name="AURA-V Verification Agent",
        description="Independently re-checks a detected visual incident with a vision-language model "
                    "and returns a verdict (confirmed / refuted / uncertain) to catch false positives.",
        version="1.0.0",
        supported_interfaces=[AgentInterface(url=VERIFIER_URL + "/", protocol_binding="JSONRPC")],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        skills=[AgentSkill(
            id="verify_incident", name="Verify incident",
            description="Input JSON {incident_id, claim, requested_by}. Output JSON verdict with reasons and evidence.",
            tags=["verification", "vlm", "false-positive"],
            examples=['{"incident_id": 3, "claim": "a person is holding a gun"}'],
        )],
    )

    class VerifierExecutor(AgentExecutor):
        async def execute(self, context, event_queue):
            req = json.loads(context.get_user_input() or "{}")
            result = await asyncio.to_thread(verify, int(req["incident_id"]), req.get("claim", ""),
                                             req.get("requested_by", "unknown"))
            await event_queue.enqueue_event(new_text_message(json.dumps(result), context_id=context.context_id,
                                                             task_id=context.task_id))

        async def cancel(self, context, event_queue):
            raise NotImplementedError("cancel not supported")

    handler = DefaultRequestHandlerV2(agent_executor=VerifierExecutor(), task_store=InMemoryTaskStore(), agent_card=card)
    return Starlette(routes=create_agent_card_routes(card) + create_jsonrpc_routes(handler, rpc_url="/"))


# ---------------------------------------------------------------- A2A client

async def _ask(payload):
    from a2a.client import ClientConfig, create_client
    from a2a.helpers.proto_helpers import get_message_text, new_text_message
    from a2a.types import Role, SendMessageRequest

    client = await create_client(VERIFIER_URL, ClientConfig(streaming=False))
    try:
        msg = new_text_message(json.dumps(payload), role=Role.ROLE_USER)
        async for resp in client.send_message(SendMessageRequest(message=msg)):
            if resp.HasField("message"):
                return json.loads(get_message_text(resp.message)), msg.message_id
            if resp.HasField("task"):
                for m in reversed(resp.task.history):
                    if m.role == Role.ROLE_AGENT:
                        return json.loads(get_message_text(m)), msg.message_id
                if resp.task.status.HasField("message"):
                    return json.loads(get_message_text(resp.task.status.message)), msg.message_id
        raise RuntimeError("A2A verifier returned no message")
    finally:
        await client.close()


def ask_verifier(incident_id, claim, requested_by):
    """Send a verification request over A2A. Returns (result, transport_label)."""
    payload = {"incident_id": incident_id, "claim": claim, "requested_by": requested_by}
    try:
        result, message_id = asyncio.run(_ask(payload))
        return result, f"a2a-jsonrpc ({VERIFIER_URL}, message {message_id[:8]})"
    except Exception as e:
        return verify(incident_id, claim, requested_by), f"in-process fallback (A2A unavailable: {str(e)[:60]})"


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(build_app(), host="127.0.0.1", port=config.A2A_VERIFIER_PORT, log_level="warning")
