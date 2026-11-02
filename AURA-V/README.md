# AURA-V: Autonomous Visual Incident Reasoning & Response Network

A multi-agent AI system that watches video, detects incidents (fire/smoke, falls, guns, knives, vehicle
accidents), and has a team of LLM agents investigate, verify and respond, using **MCP** for tools and
**A2A** for agent-to-agent communication, ending in an evidence-grounded report.

Course project for **CS3235 Working with LLMs** and **Computer Vision** (RVU, Sem 7).

```
Camera/clip ─► YOLO11s (fine-tuned) + ByteTrack + YOLO11-pose ─► Incident Manager ─► Team Former
                                                                                        │
          ┌─────────────────────────────── agent team ──────────────────────────────────┘
          │  Analysis · Evidence · Risk ──(A2A)──► Verification service · Response · Report
          └──► MCP tool server: frames · tracks · persistence · crowd · VLM · policy · alerts
```

## Quick start (demo)

```powershell
cd C:\Harsha\Academics\RVU\Sem-7\Projects\AURA-V
.\run_demo.ps1 -Reset          # starts MCP :8100, A2A verifier :9001 and the dashboard :8501
```
Then in the browser: **Live** → pick a clip (or Webcam) → **Start**. When an incident is ready, the agent
team starts automatically; watch the conversation, then open **Agent Room** and **Report**.

Optional: open Langflow Desktop and switch the sidebar **Agent backend** to `langflow`.

## What is where

| Folder | Contents |
|---|---|
| `cv/` | `detector.py` (YOLO11s + ByteTrack + pose, OpenVINO), `pose_fall.py`, `incident_manager.py` (persistence rules, fusion, evidence frames), `pipeline.py` |
| `mcp_server/` | MCP tool server (10 tools), streamable HTTP at `http://127.0.0.1:8100/mcp` |
| `agents/` | `orchestrator.py` (dynamic / fixed / single), `verifier_a2a.py` (A2A service + client), `backends.py` (Langflow or direct), `mcp_tools.py` (MCP client) |
| `prompts/` | One prompt per agent - shared by Langflow flows and the direct backend |
| `core/` | config, SQLite store, LLM/VLM client (NVIDIA NIM primary, Gemini fallback) |
| `app/` | Streamlit dashboard |
| `eval/` | `run_eval.py`, `clips/` + `labels.csv`, `results/` |
| `langflow/` | Exported Langflow flows (backup) |

## Models

| Role | Model | Where |
|---|---|---|
| Incident detector | YOLO11s fine-tuned, 6 classes (mAP50 0.758) | local CPU, OpenVINO, ~24 FPS |
| Pose (fall check) | YOLO11n-pose | local CPU, OpenVINO |
| Agent LLM | `nvidia/nemotron-3.5-lightning-30b-a3b` (reasoning off) | NVIDIA NIM free API |
| Vision-language model | `nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA NIM free API |
| Backup LLM + VLM | `gemini-3.5-flash` | Gemini free API |

## Agents

| Agent | Job |
|---|---|
| Team Former | Reads the incident and picks which specialists to involve, with a question for each |
| Analysis | Timeline and narrative (detections + VLM description) |
| Evidence | Persistence, best frames, tracks, evidence gaps |
| Risk | Severity from policy, crowd, past incidents |
| Verification | **Separate A2A service** (Agent Card at `:9001/.well-known/agent-card.json`); sceptical VLM re-check for false positives |
| Response | Final severity, alert level and actions per policy |
| Report | Markdown report with event/frame citations |

Coordination features: agents **ask each other questions** (and can **recruit** an agent that was not picked),
askers **revise** their answers, a **guardrail** forces verification before any high/critical alert, and every
message is logged in an A2A-style envelope. Failures fall back gracefully: NIM → Gemini, Langflow → direct,
A2A → in-process, MCP HTTP → in-process MCP.

## Langflow setup (one time)

1. In Langflow Desktop: **New Flow → Blank Flow**, name it exactly **`AURA-V Agent Template`**.
2. Add **Chat Input → Agent → Chat Output**.
3. Agent: model provider **NVIDIA**, model `nvidia/nemotron-3.5-lightning-30b-a3b`, your NVIDIA API key.
4. Add **MCP Tools** → add server → Streamable HTTP `http://127.0.0.1:8100/mcp` → connect its *Toolset* to the Agent's *Tools*.
5. Run `.\.venv\Scripts\python.exe scripts\langflow_setup.py --test` → creates the 8 flows `AURA-V <Role>` from the template.

Notes: with the `langflow` backend each agent can call MCP tools itself, so an investigation takes ~2-3 min
(vs ~45 s direct), and LLM calls made inside Langflow are not counted in the cost metrics - run the evaluation with
the `direct` backend. Re-run `langflow_setup.py` whenever you edit a prompt in `prompts/`.

## Evaluation

```powershell
.\.venv\Scripts\python.exe -m eval.run_eval                 # fresh run: clears incidents, all clips, 3 modes
.\.venv\Scripts\python.exe -m eval.run_eval --resume        # continue after stopping with Ctrl+C
```
Progress is checkpointed after every clip and every agent run (`eval/results/progress_part*.jsonl`), so a
stopped run loses at most the clip or investigation that was in progress. Don't reset the database between
pausing and resuming.
- **Detector:** P 0.764, R 0.691, mAP50 0.758, mAP50-95 0.456 (validation, from training).
- **Incident detection:** expected type opened? delay after the real event? wrong incidents? (`incident_eval.csv`)
- **Agents:** decision accuracy vs ground truth, evidence-grounding rate of report citations, LLM/VLM calls,
  tokens, A2A calls, wall time for single vs fixed vs dynamic (`agent_eval.csv`, `agent_eval_summary.csv`).

Add clips to `eval/clips/` and a row to `eval/clips/labels.csv` (`clip,expected_type,is_real,event_start_s,notes`).

## Useful commands

```powershell
.\scripts\services.ps1 status|start|stop|restart       # background services
.\.venv\Scripts\python.exe -m cv.pipeline --source eval\clips\commons\ABOedit2015-Video-Fire.webm --show
.\.venv\Scripts\python.exe -m agents.orchestrator --incident 1 --mode dynamic
.\.venv\Scripts\python.exe scripts\check_llm.py           # test API keys and models
.\.venv\Scripts\python.exe scripts\reset_db.py            # clear incidents before a clean demo
```

## Demo script (5 minutes)

1. **Overview tab** - architecture: CV → incidents → dynamic agent team → MCP tools / A2A verifier.
2. **Live** → fire clip → boxes + tracks, incident opens at 0.2 s, team forms, conversation streams in.
3. **Agent Room** → team graph (red dashed = A2A). Risk says HIGH from policy, Verification (over A2A)
   says **REFUTED - fireplace**, Response downgrades to LOW. Open the Agent Card link in the sidebar.
4. **Report** → Markdown report with event/frame citations + evidence frames + alerts.
5. **Evaluation** → detector metrics, incident detection table, dynamic vs fixed vs single comparison.
6. **Webcam** → a teammate lies down on the floor (fall) or holds up a phone showing a knife picture.
   Turn on **🗣️ Live captions** (the VLM describes the scene every few seconds without pausing the video),
   or press **📝 Describe scene** to caption the current frame.

## Known limitations (be upfront about these)

- The `accident` class is the weakest: on the dashcam clip it missed the real collision (~5.5 s) and fired
  13 s later on a pedestrian; verification correctly found no collision in those frames, so the incident was
  missed rather than wrongly alarmed. Frame-level detection cannot see an event it never boxes.
- Free API tiers are rate-limited (NIM ~40 req/min) and latency varies; a 30 s timeout falls back to Gemini.
- Evaluation set is small; numbers show the method, not statistically strong results.
