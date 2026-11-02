"""Coordinates the AURA-V agent team for one incident.

Modes (compared in the evaluation):
  dynamic : Team Former picks the specialists; agents can ask each other questions (and recruit agents
            that were not picked); askers revise their answer; Response decides; Report writes up.
  fixed   : every specialist always runs once, no questions between agents (a classic fixed pipeline).
  single  : one agent gets all the tool results and does everything alone.

Every inter-agent message is stored in an A2A-style envelope (messages table) so the UI can replay the conversation.
Verification always goes over the real A2A protocol to the verifier service (with in-process fallback).

CLI:  python -m agents.orchestrator --incident 1 [--mode dynamic|fixed|single] [--backend direct|langflow]
"""
import argparse
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from agents import reality_check
from agents.backends import run_agent
from agents.mcp_tools import call_tools
from agents.verifier_a2a import ask_verifier
from core import config, db, llm

SPECIALISTS = ("analysis", "evidence", "risk", "verification")
DEFAULT_QUESTIONS = {
    "analysis": "What happened, in what order, and who is involved?",
    "evidence": "How strong is the visual evidence for this incident?",
    "risk": "How severe is this incident and why?",
    "verification": "Is this incident real or a false positive?",
}
MAX_ASKS = 3
RESULTS_DIR = config.ROOT / "eval" / "results" / "runs"


def _tools_for(role, inc):
    iid, itype = inc["id"], inc["type"]
    if role == "analysis":
        return [("events", "get_events", {"incident_id": iid, "limit": 25}),
                ("crowd", "crowd_density", {"incident_id": iid}),
                ("vlm", "vlm_describe", {"incident_id": iid, "question":
                    "Describe what is happening in these CCTV frames, in time order: people, objects, actions and any danger."})]
    if role == "evidence":
        return [("frames", "get_evidence_frames", {"incident_id": iid, "max_frames": 6}),
                ("persistence", "check_persistence", {"incident_id": iid, "cls": itype}),
                ("events", "get_events", {"incident_id": iid, "cls": itype, "limit": 40})]
    if role == "risk":
        return [("policy", "get_policy", {"incident_type": itype}),
                ("past", "query_past_incidents", {"incident_type": itype}),
                ("crowd", "crowd_density", {"incident_id": iid})]
    if role == "response":
        return [("policy", "get_policy", {"incident_type": itype})]
    return []


def _brief(out):
    """One readable line from any agent output, for the conversation view."""
    if not isinstance(out, dict):
        return str(out)[:160]
    for key in ("answer", "summary", "persistence", "rationale"):
        if out.get(key):
            return str(out[key])[:200]
    if out.get("severity"):
        return f"severity {out['severity']} (conf {out.get('confidence')}): " + "; ".join(out.get("factors", [])[:2])
    if out.get("findings"):
        return "; ".join(f.get("claim", "") for f in out["findings"][:2] if isinstance(f, dict))
    return json.dumps(out)[:160]


def _card(inc):
    keep = ("id", "type", "source", "first_frame", "last_frame", "peak_conf", "signals", "detections_by_class")
    return {k: inc.get(k) for k in keep}


class Investigation:
    def __init__(self, incident_id, mode="dynamic", backend=None, store=True):
        self.iid = incident_id
        self.mode = mode
        self.backend = backend or config.AGENT_BACKEND
        self.store = store
        self.messages = []
        self.tool_calls = 0
        self.a2a_calls = 0
        self.failures = 0
        self.rc = {"checks": 0, "issues": [], "corrections": 0}
        self.backends_used = set()

    # ------------------------------------------------------------ messaging
    def log(self, sender, receiver, kind, text, data=None, protocol="aura-bus"):
        envelope = {
            "protocol": protocol, "messageId": str(uuid.uuid4()), "contextId": f"incident-{self.iid}",
            "mode": self.mode, "role": "agent",
            "parts": [{"kind": "text", "text": text}] + ([{"kind": "data", "data": data}] if data is not None else []),
        }
        if self.store:
            db.log_message(self.iid, sender, receiver, kind, envelope)
        self.messages.append({"sender": sender, "receiver": receiver, "kind": kind, "text": text})

    def tools(self, role, inc):
        calls = _tools_for(role, inc)
        if not calls:
            return {}
        results, transport = call_tools(calls)
        self.tool_calls += len(calls)
        if role == "evidence":  # follow-up: trajectory of the most frequently seen track
            tracks = [e["track_id"] for e in results.get("events", []) if isinstance(e, dict) and e.get("track_id") is not None]
            if tracks:
                top = max(set(tracks), key=tracks.count)
                more, _ = call_tools([("track", "get_track_history", {"incident_id": inc["id"], "track_id": top})])
                results.update(more)
                self.tool_calls += 1
        results["_transport"] = transport
        return results

    def agent(self, role, payload, as_json=True):
        out, used = run_agent(role, payload, as_json=as_json, backend=self.backend)
        self.backends_used.add(used.split(" ")[0])
        return out

    def verify(self, inc, claim, requested_by):
        self.log(requested_by, "verification", "a2a_request", claim, {"incident_id": self.iid}, protocol="a2a-jsonrpc")
        result, transport = ask_verifier(self.iid, claim, requested_by)
        self.a2a_calls += 1
        self.tool_calls += 4  # get_incident + frames + persistence + vlm inside the verifier
        text = f"{result.get('verdict', '?').upper()} (confidence {result.get('confidence', '?')}): " + \
               "; ".join(result.get("reasons", [])[:2])
        self.log("verification", requested_by, "a2a_response", text, result, protocol=transport)
        return result

    # ------------------------------------------------------------ main flow
    def run(self):
        t0, wall_start = time.perf_counter(), time.time()
        llm.CURRENT_INCIDENT = self.iid
        if self.store:
            db.execute("UPDATE incidents SET status='investigating' WHERE id=?", (self.iid,))
        inc, _ = call_tools([("inc", "get_incident", {"incident_id": self.iid})])
        inc = inc["inc"]
        self.tool_calls += 1
        card = _card(inc)
        self.log("incident_manager", "orchestrator", "incident",
                 f"Incident #{self.iid}: {inc['type']} on {inc['source']} (peak conf {inc['peak_conf']:.2f})", card)

        result = self._run_single(inc, card) if self.mode == "single" else self._run_team(inc, card)

        # all processes (orchestrator, MCP server, A2A verifier) log their model calls to llm_usage, tagged with the
        # incident; filtering on it keeps calls from anything else running at the same time (e.g. the dashboard) out
        usage = db.rows("SELECT * FROM llm_usage WHERE ts BETWEEN ? AND ? AND incident_id=?",
                        (wall_start, time.time() + 1, self.iid))
        result.update({
            "incident_id": self.iid, "incident_type": inc["type"], "mode": self.mode,
            "backend": "+".join(sorted(self.backends_used)) or "direct",
            "metrics": {
                "wall_s": round(time.perf_counter() - t0, 1),
                "llm_calls": sum(1 for u in usage if u["kind"] == "llm"),
                "vlm_calls": sum(1 for u in usage if u["kind"] == "vlm"),
                "prompt_tokens": sum(u["prompt_tokens"] or 0 for u in usage),
                "completion_tokens": sum(u["completion_tokens"] or 0 for u in usage),
                "providers": sorted({u["provider"] for u in usage}),
                "tool_calls": self.tool_calls, "a2a_calls": self.a2a_calls, "messages": len(self.messages),
                "agent_failures": self.failures,
                "rc_checks": self.rc["checks"], "rc_issues": len(self.rc["issues"]),
                "rc_corrections": self.rc["corrections"],
            },
            "messages": self.messages,
        })
        if self.store:
            db.execute("UPDATE incidents SET status='investigated', team=?, severity=?, report=? WHERE id=?",
                       (json.dumps(result["team"]), result["final_severity"], result["report"], self.iid))
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        (RESULTS_DIR / f"inc{self.iid}_{self.mode}.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        return result

    def _run_team(self, inc, card):
        # 1. team formation
        if self.mode == "dynamic":
            tf = self.agent("team_former", {"incident": card})
            team = [a for a in tf.get("team", []) if a in SPECIALISTS] or ["evidence"]
            questions = {a: tf.get("questions", {}).get(a) or DEFAULT_QUESTIONS[a] for a in team}
            self.log("team_former", "all", "team_formed", f"Team: {', '.join(team)}. {tf.get('reason', '')}",
                     {"team": team, "questions": questions})
        else:
            team, questions = list(SPECIALISTS), dict(DEFAULT_QUESTIONS)
            self.log("orchestrator", "all", "team_formed", "Fixed pipeline: all specialists run.", {"team": team})

        # 2. round 1: specialists in parallel, verification over A2A in parallel
        outputs, verification = {}, None
        claim = f"The detector reports a {inc['type']} incident (peak confidence {inc['peak_conf']:.2f}). Is it real?"
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {}
            for role in team:
                if role == "verification":
                    futures[role] = pool.submit(self.verify, inc, claim, "orchestrator")
                    continue
                self.log("orchestrator", role, "task", questions[role])
                futures[role] = pool.submit(self._specialist, role, card, questions[role], inc)
            for role, fut in futures.items():
                try:
                    if role == "verification":
                        verification = fut.result()
                    else:
                        outputs[role] = fut.result()
                except Exception as e:  # failure recovery: the team continues without this agent
                    self.failures += 1
                    self.log("orchestrator", "all", "agent_failed",
                             f"{role} failed ({type(e).__name__}: {str(e)[:120]}); continuing without it.")

        # 3. questions between agents (dynamic only), with recruitment and revision
        if self.mode == "dynamic":
            verification = self._handle_asks(inc, card, team, outputs, verification)

        # 4. decision, with a guardrail: no alert of medium or above goes out unverified
        #    (v2.1: was high/critical only - unverified MEDIUM alerts let a climber and cooling-tower steam through)
        policy = self.tools("response", inc)
        decision = self._decide(card, outputs, verification, policy)
        if verification is None and decision.get("alert_level") in ("medium", "high", "critical"):
            self.log("orchestrator", "all", "guardrail",
                     f"{decision.get('alert_level')} alert without verification is not allowed - recruiting verification over A2A.")
            team.append("verification")
            verification = self.verify(inc, claim, "orchestrator")
            decision = self._decide(card, outputs, verification, policy)
        claims = dict(outputs, verification=verification or {}, response=decision)
        decision = self._reality_check_decision(inc, claims, decision, verification)
        self._raise_alert(inc, decision)

        # 5. report
        report = self.agent("report", {"incident": card, "team": team, "team_outputs": outputs,
                                       "verification": verification, "decision": decision,
                                       "conversation": [f"{m['sender']} -> {m['receiver']} [{m['kind']}]: {m['text']}"
                                                        for m in self.messages]}, as_json=False)
        self.log("report", "all", "report", "Final report written.")
        report = self._reality_check_report(report, decision, verification)
        return {"team": team, "verdict": (verification or {}).get("verdict", "not_verified"),
                "final_severity": decision.get("final_severity"), "alert_level": decision.get("alert_level"),
                "actions": decision.get("actions", []), "decision": decision, "outputs": outputs,
                "verification": verification, "report": report}

    def _decide(self, card, outputs, verification, policy):
        self.log("orchestrator", "response", "task", "Decide the final severity, alert and actions.")
        decision = self.agent("response", {"incident": card, "team_outputs": outputs, "verification": verification,
                                           "verification_ran": verification is not None, "tool_results": policy})
        self.log("response", "all", "decision",
                 f"{str(decision.get('final_severity', '?')).upper()} / alert: {decision.get('alert_level')} - "
                 f"{decision.get('alert_text', '')}", decision)
        return decision

    def _specialist(self, role, card, question, inc, extra=None):
        payload = {"incident": card, "your_question": question, "tool_results": self.tools(role, inc)}
        if extra:
            payload.update(extra)
        out = self.agent(role, payload)
        self.log(role, "orchestrator", "finding", _brief(out), out)
        return out

    def _handle_asks(self, inc, card, team, outputs, verification):
        asks = [(sender, a) for sender, out in outputs.items() for a in (out.get("asks") or [])
                if isinstance(a, dict) and a.get("to") in SPECIALISTS + ("response",) and a.get("to") != sender]
        answers = {}
        for sender, ask in asks[:MAX_ASKS]:
            target, question = ask["to"], ask.get("question", "")
            self.log(sender, target, "ask", question)
            if target not in team and target != "response":
                team.append(target)
                self.log("orchestrator", "all", "recruited", f"{target} recruited to answer {sender}.")
            try:
                if target == "verification":
                    verification = self.verify(inc, question, sender)
                    answer = verification
                else:
                    answer = self.agent(target, {"incident": card, "question_from": sender, "question": question,
                                                 "tool_results": self.tools(target, inc),
                                                 "instructions": 'Answer the question. Reply with JSON {"answer": "...", '
                                                                 '"evidence": ["..."], "confidence": 0.0}'})
                    self.log(target, sender, "answer", _brief(answer), answer)
            except Exception as e:
                self.failures += 1
                self.log("orchestrator", sender, "agent_failed", f"{target} could not answer ({str(e)[:100]}).")
                continue
            answers.setdefault(sender, []).append({"from": target, "question": question, "answer": answer})

        for sender, got in answers.items():  # askers revise once with the answers
            before = outputs[sender]
            try:
                revised = self.agent(sender, {"incident": card, "your_previous_output": before, "answers_received": got,
                                              "instructions": "Revise your output using the answers. Same JSON schema. "
                                                              "Set asks to []."})
            except Exception as e:
                self.failures += 1
                self.log("orchestrator", "all", "agent_failed", f"{sender} could not revise ({str(e)[:100]}); keeping its first answer.")
                continue
            outputs[sender] = revised
            change = ""
            if revised.get("severity") and revised.get("severity") != before.get("severity"):
                change = f" Severity {before.get('severity')} -> {revised.get('severity')}."
            self.log(sender, "all", "revised", f"Revised after answers.{change} {_brief(revised)}", revised)
        return verification

    def _raise_alert(self, inc, decision):
        level = decision.get("alert_level") or "none"
        if level == "none" or not self.store:
            return
        call_tools([("alert", "create_alert", {"incident_id": inc["id"], "level": level,
                                               "channel": decision.get("channel") or "operations",
                                               "text": decision.get("alert_text") or f"{inc['type']} incident"})])
        self.tool_calls += 1
        self.log("response", "operator", "alert", f"[{level}] {decision.get('alert_text', '')}", protocol="mcp:create_alert")

    def _run_single(self, inc, card):
        calls = {k: v for role in ("analysis", "evidence", "risk") for k, v in
                 ((f"{role}.{key}", (f"{role}.{key}", tool, args)) for key, tool, args in _tools_for(role, inc))}
        results, _ = call_tools(list(calls.values()))
        self.tool_calls += len(calls)
        self.log("orchestrator", "single_agent", "task", "Investigate this incident alone.")
        out = self.agent("single_agent", {"incident": card, "tool_results": results})
        self.log("single_agent", "all", "decision",
                 f"{out.get('verdict')} / {out.get('final_severity')} / alert: {out.get('alert_level')}", out)
        # the single agent verifies itself, so its own verdict is what the decision rules are checked against
        self_check = {"verdict": out.get("verdict"), "confidence": 1.0}
        out = self._reality_check_decision(inc, {"single_agent": out}, out, self_check)
        self._raise_alert(inc, out)
        report = self._reality_check_report(out.get("report_markdown", ""), out, self_check)
        return {"team": ["single_agent"], "verdict": out.get("verdict"), "final_severity": out.get("final_severity"),
                "alert_level": out.get("alert_level"), "actions": out.get("actions", []), "decision": out,
                "outputs": {}, "verification": None, "report": report}

    # ------------------------------------------------------------ reality check (deterministic, no LLM)
    def _reality_check_decision(self, inc, claims, decision, verification):
        facts = reality_check.Facts(inc["id"])
        known = {(i["agent"], i["type"], i["claim"]) for i in self.rc["issues"]}
        for agent, output in claims.items():
            n, found = reality_check.check_claims(agent, output, facts)
            self.rc["checks"] += n
            self.rc["issues"] += [i for i in found if (i["agent"], i["type"], i["claim"]) not in known]
        n, found, corrected = reality_check.check_decision(inc["type"], decision, verification)
        self.rc["checks"] += n
        self.rc["issues"] += found
        self.rc["corrections"] += sum(1 for i in found if i.get("action"))
        text = (f"{self.rc['checks']} checks on claims and rules: {len(self.rc['issues'])} issue(s)"
                + (f"; corrected: {corrected.get('reality_check_correction')} -> alert {corrected.get('alert_level')}"
                   if corrected.get("reality_check_correction") else ""))
        self.log("reality_check", "all", "reality_check", text, {"issues": self.rc["issues"]}, protocol="deterministic")
        return corrected

    def _reality_check_report(self, report, decision, verification):
        n, found = reality_check.check_report(report, decision, verification)
        self.rc["checks"] += n
        self.rc["issues"] += found
        if found:
            self.log("reality_check", "report", "reality_check",
                     f"report contradicts the decision in {len(found)} place(s)", {"issues": found}, protocol="deterministic")
        summary = {"checks": self.rc["checks"], "issues_count": len(self.rc["issues"]),
                   "corrections": self.rc["corrections"], "issues": self.rc["issues"]}
        return (report or "") + reality_check.report_section(summary)


def investigate(incident_id, mode="dynamic", backend=None, store=True):
    return Investigation(incident_id, mode, backend, store).run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--incident", type=int, required=True)
    ap.add_argument("--mode", default="dynamic", choices=["dynamic", "fixed", "single"])
    ap.add_argument("--backend", default=None, choices=["direct", "langflow"])
    args = ap.parse_args()
    r = investigate(args.incident, args.mode, args.backend)
    for m in r["messages"]:
        print(f"{m['sender']:>16} -> {m['receiver']:<16} [{m['kind']}] {m['text'][:150]}")
    print("\nverdict:", r["verdict"], "| severity:", r["final_severity"], "| alert:", r["alert_level"])
    print("metrics:", r["metrics"], "| backend:", r["backend"])
    print("\n" + r["report"])


if __name__ == "__main__":
    main()
