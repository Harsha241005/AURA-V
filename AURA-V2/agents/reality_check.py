"""Reality check: a deterministic (no LLM) fact-checker between the agents and the outside world.

LLM agents can cite evidence that does not exist, misstate numbers ("2.04% is below 1%") or break the decision
rules they were given. Before an alert goes out, every claim is compared with the incident data in SQLite and
every decision with the policy rules:

  citations    - every "event N" / "frame N" cited must be real evidence of THIS incident
  numbers      - peak confidence, detection counts, box sizes, frame ranges and stated comparisons must be true
  rules        - the decision must agree with the verification verdict (refuted -> no alarm, uncertain -> human review)
  report       - the report's stated severity and verdict must match the actual decision

Rule violations in the decision are corrected towards safety (escalate to human review; never silently lower an
alert for a possible weapon or fire). Factual errors are flagged; the report gets a "Reality check" section.
"""
import json
import re

from core import db

SEVERITY = ["low", "medium", "high", "critical"]
ALARM = {"medium", "high", "critical"}
COMPARE = {"below": "<", "under": "<", "less than": "<", "smaller than": "<", "lower than": "<",
           "above": ">", "over": ">", "exceeds": ">", "greater than": ">", "more than": ">", "higher than": ">"}
NUM = r"(\d+(?:\.\d+)?)"


class Facts:
    """Ground truth for one incident, read straight from the database."""

    def __init__(self, incident_id):
        self.inc = db.rows("SELECT * FROM incidents WHERE id=?", (incident_id,))[0]
        events = db.rows("SELECT id, frame_idx, cls, conf, bbox, evidence FROM events WHERE incident_id=?", (incident_id,))
        self.event_ids = {e["id"] for e in events}
        self.frames = {e["frame_idx"] for e in events}
        self.counts = {}
        for e in events:
            self.counts[e["cls"]] = self.counts.get(e["cls"], 0) + 1
        self.boxes = []
        for e in events:
            if e["evidence"]:
                x1, y1, x2, y2 = json.loads(e["bbox"])
                self.boxes.append((round(x2 - x1), round(y2 - y1)))
        self.first = self.inc["first_frame"] or 0
        self.last = self.inc["last_frame"] or 0


def _texts(obj, path=""):
    """Every string inside an agent output, with where it came from."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if not str(k).startswith("_"):
                yield from _texts(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _texts(v, f"{path}[{i}]")


def check_claims(agent, output, facts):
    """Fact-check one agent's output. Returns (checks_run, issues)."""
    checks, issues, seen = 0, [], set()

    def issue(kind, claim, fact):
        if (kind, claim) in seen:  # the same wrong claim repeated counts once
            return
        seen.add((kind, claim))
        issues.append({"agent": agent, "type": kind, "claim": claim[:140], "fact": fact})

    for where, text in _texts(output):
        for m in re.finditer(r"\bevents?\s*(?:id\s*)?#?(\d+)", text, flags=re.I):
            checks += 1
            if int(m.group(1)) not in facts.event_ids:
                issue("citation", m.group(0), f"event {m.group(1)} is not evidence of incident #{facts.inc['id']}")
        for m in re.finditer(r"\bframes?\s*#?(\d+)(?:\s*(?:-|–|to)\s*(\d+))?", text, flags=re.I):
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
            checks += 1
            if m.group(2):
                if a < facts.first - 30 or b > facts.last + 30:
                    issue("frame_range", m.group(0), f"incident spans frames {facts.first}-{facts.last}")
            elif a not in facts.frames and not facts.first - 30 <= a <= facts.last + 30:
                issue("citation", m.group(0), f"frame {a} is outside the incident (frames {facts.first}-{facts.last})")
        for m in re.finditer(r"peak\s+(?:detector\s+)?conf(?:idence)?\s*(?:of|is|=|:)?\s*(0?\.\d+)", text, flags=re.I):
            checks += 1
            if abs(float(m.group(1)) - (facts.inc["peak_conf"] or 0)) > 0.02:
                issue("number", m.group(0), f"peak confidence is {facts.inc['peak_conf']:.3f}")
        for m in re.finditer(r"(\d+)\s+(fire|smoke|accident|fall|gun|knife|person)\s+detections", text, flags=re.I):
            checks += 1
            real = facts.counts.get(m.group(2).lower(), 0)
            if abs(int(m.group(1)) - real) > max(2, 0.1 * real):
                issue("number", m.group(0), f"database has {real} {m.group(2).lower()} detections")
        for m in re.finditer(r"(\d+)\s*[x×]\s*(\d+)\s*px", text, flags=re.I):
            checks += 1
            w, h = int(m.group(1)), int(m.group(2))
            if facts.boxes and not any(abs(w - bw) <= 3 and abs(h - bh) <= 3 for bw, bh in facts.boxes):
                issue("number", m.group(0), f"evidence boxes are {', '.join(f'{a}x{b}' for a, b in facts.boxes[:4])} px")
        words = "|".join(sorted(COMPARE, key=len, reverse=True))
        # the number must sit right next to the comparison ("2.04% of frame, below 1%"); a long gap or another number
        # in between means the two numbers belong to different phrases ("0.5 after frame 30, ... drops below 0.5")
        for m in re.finditer(NUM + r"\s*(%|px)?[^.;()\d]{0,15}?\b(" + words + r")\b[^.;()\d]{0,15}?" + NUM, text, flags=re.I):
            checks += 1
            left, op, right = float(m.group(1)), COMPARE[m.group(3).lower()], float(m.group(4))
            if (op == "<" and not left < right) or (op == ">" and not left > right):
                issue("logic", m.group(0), f"{left:g} is not {m.group(3).lower()} {right:g}")
        for m in re.finditer(NUM + r"\s*(%|px)?\s*([<>])\s*" + NUM, text):
            checks += 1
            left, op, right = float(m.group(1)), m.group(3), float(m.group(4))
            if (op == "<" and not left < right) or (op == ">" and not left > right):
                issue("logic", m.group(0), f"{left:g} {op} {right:g} is false")
    return checks, issues


def _policy_default(incident_type):
    from core import config
    policies = json.loads(config.POLICIES_PATH.read_text(encoding="utf-8"))
    return (policies.get(incident_type) or {}).get("default_severity")


def check_decision(incident_type, decision, verification):
    """Check the decision against the verification verdict and the policy rules.
    Returns (checks_run, issues, corrected_decision). Corrections only ever move towards human review."""
    d = dict(decision)
    alert = str(d.get("alert_level") or "none").lower()
    sev = str(d.get("final_severity") or "").lower()
    verdict = str((verification or {}).get("verdict") or "not_verified").lower()
    conf = float((verification or {}).get("confidence") or 0)
    checks, issues = 3, []

    def fix(rule, new_alert, why):
        issues.append({"agent": "response", "type": "rule", "claim": f"alert={alert}, verification={verdict}",
                       "fact": why, "action": f"alert_level {alert} -> {new_alert}"})
        d["alert_level"] = new_alert
        d.setdefault("actions", [])
        d["actions"] = list(d["actions"]) + ["Reality check: a human operator must review this incident before acting."]
        d["reality_check_correction"] = rule

    if verdict == "refuted" and conf >= 0.8 and alert in ALARM:
        fix("refuted_but_alarmed", "needs_human_review",
            "verification refuted the incident but an alarm was raised - conflicting agents need a human")
    elif verdict == "uncertain" and alert in ("none", "low"):
        fix("uncertain_but_dismissed", "needs_human_review",
            "verification was uncertain, so the incident cannot be dismissed without a human")
    elif verdict == "not_verified" and alert in ALARM:
        fix("unverified_alert", "needs_human_review", "alerts of medium or above require verification")
    elif verdict == "confirmed":
        floor = _policy_default(incident_type)
        if floor and (alert not in SEVERITY or SEVERITY.index(alert) < SEVERITY.index(floor)):
            issues.append({"agent": "response", "type": "rule", "claim": f"alert={alert}, verification=confirmed",
                           "fact": f"a confirmed {incident_type} incident cannot be below the policy default ({floor})",
                           "action": f"alert_level {alert} -> {floor}"})
            d["alert_level"] = floor
            d["reality_check_correction"] = "confirmed_below_policy"
    if sev in SEVERITY and alert in SEVERITY and abs(SEVERITY.index(sev) - SEVERITY.index(alert)) > 1:
        issues.append({"agent": "response", "type": "consistency", "claim": f"severity={sev}, alert={alert}",
                       "fact": "alert level is more than one step away from the final severity"})
    return checks, issues, d


def check_report(report, decision, verification):
    """The written report must state the same severity and verdict that were actually decided."""
    checks, issues = 0, []
    sev = str(decision.get("final_severity") or "").lower()
    m = re.search(r"final severity\W{0,6}(low|medium|high|critical)", report or "", flags=re.I)
    if m and sev:
        checks += 1
        if m.group(1).lower() != sev:
            issues.append({"agent": "report", "type": "consistency", "claim": m.group(0),
                           "fact": f"the decided final severity is {sev}"})
    verdict = str((verification or {}).get("verdict") or "").lower()
    m = re.search(r"verification(?: verdict)?\W{0,6}(confirmed|refuted|uncertain)", report or "", flags=re.I)
    if m and verdict:
        checks += 1
        if m.group(1).lower() != verdict:
            issues.append({"agent": "report", "type": "consistency", "claim": m.group(0),
                           "fact": f"the verification verdict was {verdict}"})
    return checks, issues


def report_section(summary):
    lines = [f"\n\n### Reality check\n{summary['checks']} automatic checks against the incident data and decision rules: "
             f"**{summary['issues_count']} issue(s)**, {summary['corrections']} correction(s)."]
    for i in summary["issues"][:10]:
        lines.append(f"- **{i['agent']}** ({i['type']}): \"{i['claim']}\" - {i['fact']}"
                     + (f" → *{i['action']}*" if i.get("action") else ""))
    return "\n".join(lines)
