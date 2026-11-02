"""AURA-V dashboard.   Run:  streamlit run app/streamlit_app.py"""
import json
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2
import pandas as pd
import streamlit as st

from core import config, db

st.set_page_config(page_title="AURA-V2", page_icon="🛰️", layout="wide")

AVATAR = {"team_former": "🧭", "analysis": "🧠", "evidence": "🔎", "risk": "⚠️", "verification": "✅",
          "response": "🚒", "report": "📝", "orchestrator": "🎛️", "incident_manager": "📹",
          "single_agent": "🤖", "operator": "👮", "all": "📢", "reality_check": "🔬"}
KIND_ICON = {"incident": "🚨", "team_formed": "👥", "task": "📋", "finding": "🔎", "a2a_request": "🔗",
             "a2a_response": "🔗", "ask": "❓", "answer": "💬", "recruited": "➕", "revised": "♻️",
             "guardrail": "🛡️", "decision": "⚖️", "alert": "📣", "report": "📄", "agent_failed": "💥", "error": "💥", "reality_check": "🔬"}
SEV_COLOR = {"low": "green", "medium": "orange", "high": "red", "critical": "violet"}
CLIP_DIR = ROOT / "eval" / "clips"
EVAL_DIR = ROOT / "eval" / "results"


# ---------------------------------------------------------------- helpers

def port_up(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def incidents():
    return db.rows("SELECT * FROM incidents ORDER BY id DESC")


def messages(iid):
    out = []
    for m in db.rows("SELECT * FROM messages WHERE incident_id=? ORDER BY id", (iid,)):
        env = json.loads(m["content"])
        parts = env.get("parts", [])
        m["text"] = next((p["text"] for p in parts if p.get("kind") == "text"), "")
        m["data"] = next((p["data"] for p in parts if p.get("kind") == "data"), None)
        m["protocol"] = env.get("protocol", "")
        m["mode"] = env.get("mode", "")
        out.append(m)
    return out


def start_investigation(iid, mode="dynamic", backend=None):
    runs = st.session_state.setdefault("runs", {})
    key = (iid, mode)
    if key in runs and runs[key].is_alive():
        return

    def work():
        from agents.orchestrator import investigate
        try:
            investigate(iid, mode=mode, backend=backend)
        except Exception as e:
            db.log_message(iid, "orchestrator", "all", "error", {"parts": [{"kind": "text", "text": f"Investigation failed: {e}"}]})

    t = threading.Thread(target=work, daemon=True)
    t.start()
    runs[key] = t


def team_graph(msgs, team):
    agents = ["team_former", "analysis", "evidence", "risk", "verification", "response", "report"]
    lines = ['digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fontname="Helvetica"];',
             'edge [fontname="Helvetica", fontsize=9];',
             'incident_manager [label="📹 CV Incident\\nManager", fillcolor="#ffe0e0"];',
             'orchestrator [label="🎛️ Orchestrator", fillcolor="#e0e8ff"];']
    for a in agents:
        active = a in team or a in ("team_former", "response", "report") and any(m["sender"] == a for m in msgs)
        color = "#d4f5d4" if active else "#eeeeee"
        font = "black" if active else "gray60"
        label = f"{AVATAR[a]} {a.replace('_', ' ').title()}" + ("\\n(A2A service)" if a == "verification" else "")
        lines.append(f'{a} [label="{label}", fillcolor="{color}", fontcolor="{font}"];')
    lines.append('operator [label="👮 Operator", fillcolor="#fff3cd"];')
    seen = {}
    for m in msgs:
        s, r = m["sender"], m["receiver"]
        if r == "all" or s == r:
            continue
        seen.setdefault((s, r), set()).add(m["kind"])
    for (s, r), kinds in seen.items():
        a2a = any(k.startswith("a2a") for k in kinds)
        style = 'color="red", style=dashed, penwidth=2' if a2a else ('color="#7a5af8", penwidth=2' if kinds & {"ask", "answer"} else 'color="gray40"')
        label = "A2A" if a2a else ",".join(sorted(kinds))[:24]
        lines.append(f'{s} -> {r} [label="{label}", {style}];')
    lines.append("}")
    return "\n".join(lines)


def render_conversation(msgs):
    """Render into the current container (call inside a `with` block)."""
    for m in msgs:
        with st.chat_message(m["sender"], avatar=AVATAR.get(m["sender"], "💠")):
            proto = f" · `{m['protocol']}`" if m["protocol"] and m["protocol"] != "aura-bus" else ""
            st.markdown(f"**{m['sender']} → {m['receiver']}** {KIND_ICON.get(m['kind'], '')} *{m['kind']}*{proto}  \n{m['text']}")
            if m["data"] and m["kind"] in ("finding", "a2a_response", "decision", "answer", "revised", "team_formed",
                                           "reality_check"):
                with st.expander("details", expanded=False):
                    st.json(m["data"])


# ---------------------------------------------------------------- sidebar

with st.sidebar:
    st.title("🛰️ AURA-V2")
    st.caption("Autonomous Visual Incident Reasoning & Response Network · version 2")
    st.subheader("System status")
    lf_up = port_up(7860)
    for name, ok, detail in [
        ("MCP tool server", port_up(config.MCP_PORT), f":{config.MCP_PORT}/mcp"),
        ("A2A verifier", port_up(config.A2A_VERIFIER_PORT), f":{config.A2A_VERIFIER_PORT}"),
        ("Langflow", lf_up, ":7860"),
        ("NVIDIA NIM key", bool(config.NVIDIA_API_KEY), config.NIM_LLM_MODEL.split("/")[-1]),
        ("Gemini key (backup)", bool(config.GEMINI_API_KEY), config.GEMINI_MODEL),
    ]:
        st.markdown(f"{'🟢' if ok else '🔴'} **{name}** <span style='color:gray;font-size:0.8em'>{detail}</span>",
                    unsafe_allow_html=True)
    st.divider()
    backend = st.radio("Agent backend", ["direct", "langflow"], index=0 if config.AGENT_BACKEND == "direct" else 1,
                       help="langflow = every agent runs as a Langflow flow. direct = same prompts called from Python (fallback).")
    config.AGENT_BACKEND = backend
    if backend == "langflow" and not lf_up:
        st.warning("Langflow is not running - agents will fall back to direct.")
    if port_up(config.A2A_VERIFIER_PORT):
        st.markdown(f"[A2A Agent Card ↗](http://127.0.0.1:{config.A2A_VERIFIER_PORT}/.well-known/agent-card.json)")
    if st.button("🧹 Reset all incidents", help="Clears incidents, messages, alerts and evidence frames"):
        import shutil
        for t in ("events", "incidents", "messages", "tool_calls", "alerts", "llm_usage"):
            db.execute(f"DELETE FROM {t}")
        shutil.rmtree(config.EVIDENCE_DIR, ignore_errors=True)
        st.session_state.pop("runs", None)
        st.rerun()

tab_overview, tab_live, tab_room, tab_report, tab_eval = st.tabs(
    ["🏠 Overview", "🎥 Live", "🤖 Agent Room", "📄 Report", "📊 Evaluation"])

# ---------------------------------------------------------------- overview

with tab_overview:
    st.header("How AURA-V works")
    st.graphviz_chart("""
digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box, style="rounded,filled", fontname="Helvetica"];
  cam [label="🎥 Camera / clip", fillcolor="#ffe0e0"];
  cv [label="Computer Vision\\nYOLO11s (fine-tuned, 6 classes)\\nByteTrack · YOLO11-pose\\nOpenVINO on CPU", fillcolor="#ffe0e0"];
  im [label="Incident Manager\\npersistence rules · fusion\\nevidence frames", fillcolor="#ffe0e0"];
  tf [label="🧭 Team Former\\n(dynamic team)", fillcolor="#d4f5d4"];
  team [label="🧠 Analysis  🔎 Evidence\\n⚠️ Risk  🚒 Response  📝 Report", fillcolor="#d4f5d4"];
  ver [label="✅ Verification agent\\nA2A service (JSON-RPC)", fillcolor="#d4f5d4"];
  mcp [label="MCP tool server\\nframes · tracks · persistence\\ncrowd · VLM · policy · alerts", fillcolor="#e0e8ff"];
  llm [label="NVIDIA NIM\\nNemotron 3.5 LLM + VLM\\n(Gemini backup)", fillcolor="#fff3cd"];
  out [label="📄 Evidence-grounded report\\n📣 Alert", fillcolor="#fff3cd"];
  cam -> cv -> im -> tf -> team;
  team -> ver [label="A2A", color=red, style=dashed, fontcolor=red];
  team -> mcp [label="MCP"]; ver -> mcp [label="MCP"];
  team -> llm [style=dotted]; ver -> llm [style=dotted]; team -> out;
}""", width="stretch")
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Computer Vision**\n- Fine-tuned YOLO11s: fire, smoke, accident, fall, gun, knife\n"
                "- ByteTrack object tracking\n- Pose-based fall check (YOLO11-pose)\n- Persistence rules turn detections into incidents")
    c2.markdown("**Agents (LLM)**\n- Team Former picks specialists per incident\n- Agents question each other and revise\n"
                "- Guardrail: no high alert without verification\n- Runs in Langflow or directly (fallback)")
    c3.markdown("**Protocols**\n- **MCP**: every tool call (frames, tracks, VLM, policy, alerts)\n"
                "- **A2A**: verification agent is a separate service with an Agent Card\n- Every message is logged for audit")

# ---------------------------------------------------------------- live

with tab_live:
    clips = sorted(p for p in CLIP_DIR.rglob("*") if p.suffix.lower() in (".mp4", ".webm", ".avi", ".mov", ".mkv"))
    c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
    choice = c1.selectbox("Source", ["📷 Webcam"] + [str(p.relative_to(CLIP_DIR)) for p in clips])
    stride = c2.number_input("Frame stride", 1, 5, 1 if choice.startswith("📷") else 2)
    auto = c3.toggle("Auto-investigate", value=True, help="Start the agent team as soon as an incident is ready")
    mode = c4.selectbox("Team mode", ["dynamic", "fixed", "single"])
    b1, b2, b3, b4, b5 = st.columns([1, 1, 1.4, 1.4, 1.2])
    run = b1.button("▶ Start", type="primary")
    b2.button("⏹ Stop")
    describe_now = b3.button("📝 Describe scene", help="Caption the last frame shown (or grab one from the source) "
                                                        "with the vision-language model")
    live_caps = b4.toggle("🗣️ Live captions", value=False,
                          help="Describe the scene every few seconds while the video plays (runs in the background)")
    cap_every = b5.number_input("every (s)", 4, 30, 8, disabled=not live_caps)

    left, right = st.columns([3, 2])
    frame_box = left.empty()
    stats_box = left.empty()
    caption_box = left.empty()

    def show_captions(caps):
        if caps:
            caption_box.markdown("\n\n".join(
                (f"🗣️ **t={c['video_time_s']}s** · " if c.get("video_time_s") is not None else "🗣️ ")
                + f"{c['text']}  <span style='color:gray;font-size:0.8em'>({c['latency_s']}s)</span>"
                for c in caps[:3]), unsafe_allow_html=True)

    if describe_now and not run:
        from cv.captioner import describe
        frame, t = st.session_state.get("last_raw"), st.session_state.get("last_t")
        if frame is None:  # nothing played yet: grab a frame from the selected source
            if choice.startswith("📷"):
                cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
                for _ in range(5):  # let the camera auto-expose
                    ok, frame = cap.read()
            else:
                cap = cv2.VideoCapture(str(CLIP_DIR / choice))
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) * 0.3))
                ok, frame = cap.read()
                t = round(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000, 1)
            cap.release()
        if frame is None:
            st.error("Could not read a frame from the source.")
        else:
            frame_box.image(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), width="stretch")
            with st.spinner("Describing the scene with the vision-language model…"):
                result = describe(frame, t)
            st.session_state.setdefault("captions", []).insert(0, result)
            stats_box.caption(f"model: {result['model']}")
            show_captions(st.session_state["captions"])
    right.subheader("Incidents")
    inc_box = right.container()
    right.subheader("Agent conversation (live)")
    chat_box = right.empty()

    if run:
        from cv.pipeline import Pipeline
        source = "0" if choice.startswith("📷") else str(CLIP_DIR / choice)

        @st.cache_resource
        def detector():
            from cv.detector import Detector
            return Detector()

        pipe = Pipeline(source, stride=int(stride), detector=detector())
        started, latest, last_chat = set(), None, 0.0
        log_lines = []
        captioner, shown_cap = None, None
        if live_caps:
            from cv.captioner import LiveCaptioner
            captioner = LiveCaptioner(every_s=float(cap_every))
        for out in pipe.frames():
            st.session_state["last_raw"], st.session_state["last_t"] = out["raw"], out["video_time_s"]
            frame_box.image(cv2.cvtColor(out["frame"], cv2.COLOR_BGR2RGB), width="stretch")
            stats_box.caption(f"frame {out['frame_idx']} · t={out['video_time_s']}s · {out['fps']} FPS · "
                              f"{len(out['detections'])} detections · {out['people']} people"
                              + (" · 🗣️ captioning…" if captioner and captioner.busy else ""))
            if captioner:
                captioner.maybe_submit(out["raw"], out["video_time_s"])
                if captioner.history and captioner.history[0] is not shown_cap:
                    shown_cap = captioner.history[0]
                    st.session_state["captions"] = list(captioner.history)
                    show_captions(st.session_state["captions"])
            for ch in out["changes"]:
                log_lines.append(f"`t={out['video_time_s']}s` **#{ch['incident_id']} {ch['type']}** {ch['event']}")
                latest = ch["incident_id"]
                if ch["event"] == "ready" and auto and ch["incident_id"] not in started:
                    started.add(ch["incident_id"])
                    start_investigation(ch["incident_id"], mode, backend)
            if log_lines:
                inc_box.markdown("\n\n".join(log_lines[-6:]))
            if latest and time.time() - last_chat > 1.0:
                last_chat = time.time()
                with chat_box.container(height=420):
                    render_conversation(messages(latest)[-8:])
        if latest:
            st.success("Clip finished. Open the **Agent Room** and **Report** tabs for the full investigation.")

# ---------------------------------------------------------------- agent room

def incident_picker(key):
    incs = incidents()
    if not incs:
        st.info("No incidents yet. Run a clip or the webcam in the Live tab.")
        return None
    labels = {f"#{i['id']} · {i['type']} · {i['source']} · {i['status']}" + (f" · {i['severity']}" if i["severity"] else ""): i
              for i in incs}
    return labels[st.selectbox("Incident", list(labels), key=key)]


with tab_room:
    inc = incident_picker("room_inc")
    if inc:
        msgs = messages(inc["id"])
        team = json.loads(inc["team"]) if inc["team"] else []
        c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
        rerun_mode = c4.selectbox("Investigate with", ["dynamic", "fixed", "single"], key="room_mode")
        if c1.button("🤖 Investigate", type="primary"):
            start_investigation(inc["id"], rerun_mode, backend)
            time.sleep(1)
            st.rerun()
        if c2.button("🔄 Refresh"):
            st.rerun()
        running = any(k[0] == inc["id"] and t.is_alive() for k, t in st.session_state.get("runs", {}).items())
        c3.markdown("⏳ **investigating…**" if running else f"status: **{inc['status']}**")

        if msgs:
            modes = sorted({m["mode"] for m in msgs if m["mode"]})
            if len(modes) > 1:
                show = st.radio("Run", modes, horizontal=True)
                msgs = [m for m in msgs if m["mode"] in (show, "")]
            gcol, ccol = st.columns([2, 3])
            with gcol:
                st.subheader("Team")
                st.graphviz_chart(team_graph(msgs, team), width="stretch")
                ver = next((m["data"] for m in reversed(msgs) if m["kind"] == "a2a_response"), None)
                if ver:
                    verdict = ver.get("verdict", "?")
                    color = {"confirmed": "red", "refuted": "green"}.get(verdict, "orange")
                    st.markdown(f"**Verification (A2A):** :{color}[**{verdict.upper()}**] · confidence {ver.get('confidence')}")
                    if ver.get("alternative_explanation"):
                        st.caption(f"Alternative explanation: {ver['alternative_explanation']}")
                dec = next((m["data"] for m in reversed(msgs) if m["kind"] == "decision"), None)
                if dec:
                    sev = str(dec.get("final_severity", "?")).lower()
                    st.markdown(f"**Decision:** :{SEV_COLOR.get(sev, 'gray')}[**{sev.upper()}**] · alert `{dec.get('alert_level')}`")
                run_file = EVAL_DIR / "runs" / f"inc{inc['id']}_{(modes[-1] if modes else 'dynamic')}.json"
                if run_file.exists():
                    met = json.loads(run_file.read_text(encoding="utf-8")).get("metrics", {})
                    st.caption(" · ".join(f"{k}: {v}" for k, v in met.items()))
            with ccol:
                st.subheader("Conversation")
                with st.container(height=640):
                    render_conversation(msgs)
        else:
            st.info("This incident has not been investigated yet. Press **Investigate**.")

# ---------------------------------------------------------------- report

with tab_report:
    inc = incident_picker("report_inc")
    if inc:
        sev = (inc["severity"] or "").lower()
        st.markdown(f"## Incident #{inc['id']}: {inc['type'].upper()} "
                    + (f":{SEV_COLOR.get(sev, 'gray')}[**{sev.upper()}**]" if sev else ""))
        st.caption(f"source {inc['source']} · frames {inc['first_frame']}–{inc['last_frame']} · "
                   f"peak confidence {inc['peak_conf']:.2f} · status {inc['status']}")
        rcol, ecol = st.columns([3, 2])
        with rcol:
            st.markdown(inc["report"] or "_No report yet - investigate this incident in the Agent Room._")
        with ecol:
            st.subheader("Evidence frames")
            frames = db.rows("SELECT id, frame_idx, cls, conf, evidence FROM events WHERE incident_id=? AND evidence IS NOT NULL "
                             "ORDER BY frame_idx", (inc["id"],))
            cols = st.columns(2)
            for i, f in enumerate(frames):
                if Path(f["evidence"]).exists():
                    cols[i % 2].image(f["evidence"], caption=f"event {f['id']} · frame {f['frame_idx']} · {f['cls']} {f['conf']:.2f}")
            alerts = db.rows("SELECT * FROM alerts WHERE incident_id=? ORDER BY id", (inc["id"],))
            if alerts:
                st.subheader("Alerts")
                for a in alerts:
                    st.error(f"[{a['level']}] {a['channel']}: {a['text']}")
            sig = json.loads(inc["signals"] or "{}")
            if sig:
                st.subheader("CV signals")
                st.json(sig)

# ---------------------------------------------------------------- evaluation

with tab_eval:
    st.header("Evaluation")
    st.subheader("1 · Detector (YOLO11s fine-tuned on Kaggle, 6 classes)")
    det_file = EVAL_DIR / "detector_metrics.json"
    if det_file.exists():
        det = json.loads(det_file.read_text(encoding="utf-8"))
        m = det["overall"]
        c = st.columns(4)
        for col, (k, label) in zip(c, [("precision", "Precision"), ("recall", "Recall"), ("map50", "mAP@50"), ("map50_95", "mAP@50-95")]):
            col.metric(label, f"{m[k]:.3f}")
        if det.get("per_class"):
            st.dataframe(pd.DataFrame(det["per_class"]), hide_index=True, width="stretch")
        st.caption(det.get("note", ""))
        for img in ("confusion_matrix_normalized.png", "BoxPR_curve.png", "results.png"):
            p = EVAL_DIR / img
            if p.exists():
                st.image(str(p), caption=img)

    for title, fname, note in [
        ("2 · Incident detection on clips", "incident_eval.csv", "Did the CV pipeline open the right incident type, how fast, and any false alarms?"),
        ("3 · Agent organisation: dynamic vs fixed vs single", "agent_eval.csv", "Same incidents, three team designs."),
    ]:
        st.subheader(title)
        st.caption(note)
        p = EVAL_DIR / fname
        if p.exists():
            df = pd.read_csv(p)
            st.dataframe(df, hide_index=True, width="stretch")
            summary = EVAL_DIR / fname.replace(".csv", "_summary.csv")
            if summary.exists():
                st.markdown("**Summary**")
                sdf = pd.read_csv(summary)
                st.dataframe(sdf, hide_index=True, width="stretch")
                if "mode" in sdf.columns:
                    num = [c for c in ("accuracy", "llm_calls", "total_tokens", "wall_s") if c in sdf.columns]
                    if num:
                        st.bar_chart(sdf.set_index("mode")[num[:1]])
        else:
            st.info(f"Run `python -m eval.run_eval` to produce {fname}.")
