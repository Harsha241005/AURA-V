"""Offline unit test of the reality check on incident #44 (gun_2): real mistakes must be caught, true claims must pass."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import reality_check as rc
from core import db

IID = 44
facts = rc.Facts(IID)
real_event = min(facts.event_ids)
box = facts.boxes[0]
print(f"facts: peak {facts.inc['peak_conf']:.3f}, frames {facts.first}-{facts.last}, evidence boxes {facts.boxes[:3]}")

ok = 0
def expect(name, cond):
    global ok
    ok += bool(cond)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")

# claims that are WRONG -> must be flagged
bad = {"reasons": ["box area 2.04% of frame, below 1% threshold",                 # logic slip seen in the V2 test run
                   "see event 99999999",                                           # citation that does not exist
                   f"peak confidence 0.91",                                         # wrong number (real 0.69)
                   "frames 5000-6000 show the gun"]}                               # outside the incident
_, issues = rc.check_claims("verification", bad, facts)
types = [i["type"] for i in issues]
expect("catches '2.04% below 1%'", any(i["type"] == "logic" and "2.04" in i["claim"] for i in issues))
expect("catches invented event citation", any(i["type"] == "citation" for i in issues))
expect("catches wrong peak confidence", any(i["type"] == "number" and "peak" in i["claim"].lower() for i in issues))
expect("catches out-of-range frames", "frame_range" in types)

# claims that are TRUE -> must pass
good = {"reasons": [f"confidence stays above 0.5 after frame {facts.first}, with occasional drops below 0.5",  # was a false positive
                    "event 1 and event 1 again",  # placeholder replaced below
                    f"short side 34 px < 40 px threshold", f"see event {real_event}",
                    f"peak confidence {facts.inc['peak_conf']:.2f}", f"box is {box[0]}x{box[1]} px",
                    f"frames {facts.first}-{facts.last}"]}
good["reasons"][1] = f"event {real_event} and event {real_event} again"
n, issues = rc.check_claims("verification", good, facts)
expect(f"true claims raise no issues, incl. the old false positive ({n} checks)", not issues)
if issues:
    print("   unexpected:", issues)
_, dup = rc.check_claims("risk", {"a": "see event 99999999", "b": "again event 99999999"}, facts)
expect("a repeated wrong citation counts once", len(dup) == 1)

# decision rules
_, iss, d = rc.check_decision("gun", {"alert_level": "high", "final_severity": "critical"}, {"verdict": "refuted", "confidence": 0.95})
expect("refuted + high alert -> human review", d["alert_level"] == "needs_human_review")
_, iss, d = rc.check_decision("fire", {"alert_level": "none", "final_severity": "low"}, {"verdict": "uncertain", "confidence": 0.5})
expect("uncertain + dismissed -> human review", d["alert_level"] == "needs_human_review")
_, iss, d = rc.check_decision("gun", {"alert_level": "high", "final_severity": "critical"}, {"verdict": "uncertain", "confidence": 0.45})
expect("uncertain + high alert for a gun is kept (never lowered)", d["alert_level"] == "high")
_, iss, d = rc.check_decision("fire", {"alert_level": "none", "final_severity": "low"}, {"verdict": "refuted", "confidence": 0.98})
expect("refuted + no alert passes", not iss)

_, iss, d = rc.check_decision("fall", {"alert_level": "none", "final_severity": "low"}, {"verdict": "confirmed", "confidence": 1.0})
expect("confirmed fall with no alert -> raised to policy default (medium)", d["alert_level"] == "medium")
_, iss, d = rc.check_decision("fire", {"alert_level": "high", "final_severity": "high"}, {"verdict": "confirmed", "confidence": 0.9})
expect("confirmed fire at policy level passes", not iss)
_, iss, d = rc.check_decision("smoke", {"alert_level": "medium", "final_severity": "medium"}, {"verdict": "not_verified"})
expect("unverified medium alert -> human review", d["alert_level"] == "needs_human_review")

# report vs decision
_, iss = rc.check_report("### Assessment\n- **Final severity**: high", {"final_severity": "low"}, {"verdict": "refuted"})
expect("report severity contradicting decision is caught", bool(iss))
print(f"\n{ok}/14 passed")
