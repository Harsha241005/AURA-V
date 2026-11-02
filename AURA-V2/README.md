# AURA-V2: Autonomous Visual Incident Reasoning & Response Network (version 2)

> **Version 2** of AURA-V, kept separate from `..\AURA-V` (v1) so both can be shown and compared.
> It runs on its own ports (MCP **8200**, A2A verifier **9101**, dashboard **8502**), its own `.venv`, database and
> results, and its Langflow flows are named `AURA-V2 <Role>` - v1 and v2 can run at the same time.
>
> **What changed in V2** (motivated by v1's evaluation, where teams rejected every false alarm but missed ~1/3 of real incidents):
> 1. **Verifier asymmetric caution**: it may only *refute* when a harmless explanation is clearly visible; small, blurry
>    or low-resolution evidence gives *uncertain* â†’ `needs_human_review` instead of silently dismissing a possible weapon.
> 2. **Visibility facts for verification**: evidence frames now report frame resolution, box size and % of frame covered.
> 3. **Deterministic verifier**: verifier LLM and VLM run at temperature 0 (v1 gave opposite verdicts on the same fire).
> 4. **Bug fixes** (also patched in v1's code after its evaluation): pose-based fall events carried confidence 0.0;
>    persistence ignored pose-based falls and only looked at the incident's last frames.
> 5. **Reality check** (`agents/reality_check.py`, deterministic, no LLM): before an alert goes out, every agent claim is
>    compared with the incident data - cited events/frames must exist, peak confidence / detection counts / box sizes /
>    frame ranges / stated comparisons must be true - and the decision must follow the rules (refuted + alarm or
>    uncertain + dismissed → `needs_human_review`; an alert for a possible weapon or fire is never silently lowered).
>    The report must state the same severity and verdict as the decision. Issues appear in the Agent Room (🔬) and in a
>    "Reality check" section of every report. Unit test: `scripts/test_reality_check.py`.
> 6. **Fair scoring**: an incident of the wrong type (e.g. "smoke" in a gun clip) counts as a false alarm to reject;
>    4 clips relabelled as non-emergencies after checking their frames (fireplace, cooling-tower steam, forensic
>    knife bagging, rock climber). The CV results (Part A) are reused from v1 - detection did not change.

## V1 vs V2 results (18 incidents x 3 modes, same labels and fair scoring)

| Mode | Version | Accuracy | Real incidents caught | False alarms rejected | Grounding | Tokens / incident | Time |
|---|---|---|---|---|---|---|---|
| Single agent | V1 | 0.78 | 0.92 | 0.40 | 0.98 | 11.9k | 38 s |
| Single agent | V2.1 | 0.72 | **1.00** | 0.00 | 0.98 | 12.7k | 21 s |
| Fixed pipeline | V1 | 0.75 | 0.65 | **1.00** | 0.97 | 34.9k | 85 s |
| Fixed pipeline | V2.1 | **0.78** | 0.77 | 0.80 | 0.98 | 39.4k | 54 s |
| Dynamic team | V1 | 0.67 | 0.62 | 0.80 | 0.93 | 25.1k | 60 s |
| **Dynamic team** | **V2.1** | **0.78** | 0.77 | 0.80 | 0.97 | **30.8k** | **41 s** |

13 real incidents, 5 false ones. **V2.1's dynamic team matches the fixed pipeline's accuracy with 22% fewer tokens and
24% less time.** V2.1 = V2 + guardrail extended to every alert of medium or above + reality-check rule "a confirmed
incident cannot go below the policy default severity".
Reality check: 2,384 automatic checks and 3 decision corrections (confirmed incidents raised to policy level, all
genuine). A manual review of the flags showed the citation checks mostly catch real mislabels (event IDs written as
frames, the incident number cited as an event), while the number and logic checks also produce false positives
(e.g. "0.793 over 3 frames", track-level peaks) - they never changed a decision.
Remaining misses: the two accidents the detector flagged after the collision (evidence frames show no crash), and the
forensic-knife scene (`knife_2`) that the more cautious verifier now confirms. The single agent catches every real
incident but alarms on every false one.
Cost figures: model calls are tagged with their incident since v2.1, so a dashboard running at the same time is not counted.

# AURA-V: Autonomous Visual Incident Reasoning & Response Network

A multi-agent AI system that watches video, detects incidents (fire/smoke, falls, guns, knives, vehicle
accidents), and has a team of LLM agents investigate, verify and respond, using **MCP** for tools and
**A2A** for agent-to-agent communication, ending in an evidence-grounded report.

Course project for **CS3235 Working with LLMs** and **Computer Vision** (RVU, Sem 7).

```
Camera/clip â”€â–º YOLO11s (fine-tuned) + ByteTrack + YOLO11-pose â”€â–º Incident Manager â”€â–º Team Former
                                                                                        â”‚
          â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€ agent team â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
          â”‚  Analysis Â· Evidence Â· Risk â”€â”€(A2A)â”€â”€â–º Verification service Â· Response Â· Report
          â””â”€â”€â–º MCP tool server: frames Â· tracks Â· persistence Â· crowd Â· VLM Â· policy Â· alerts
```

## Quick start (demo)

```powershell
cd C:\Harsha\Academics\RVU\Sem-7\Projects\AURA-V2
.\run_demo.ps1                 # starts MCP :8200, A2A verifier :9101 and the dashboard :8502
```
Then in the browser: **Live** â†’ pick a clip (or Webcam) â†’ **Start**. When an incident is ready, the agent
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
message is logged in an A2A-style envelope. Failures fall back gracefully: NIM â†’ Gemini, Langflow â†’ direct,
A2A â†’ in-process, MCP HTTP â†’ in-process MCP.

## Langflow setup (one time)

1. In Langflow Desktop: **New Flow â†’ Blank Flow**, name it exactly **`AURA-V Agent Template`**.
2. Add **Chat Input â†’ Agent â†’ Chat Output**.
3. Agent: model provider **NVIDIA**, model `nvidia/nemotron-3.5-lightning-30b-a3b`, your NVIDIA API key.
4. Add **MCP Tools** â†’ add server â†’ Streamable HTTP `http://127.0.0.1:8100/mcp` â†’ connect its *Toolset* to the Agent's *Tools*.
5. Run `.\.venv\Scripts\python.exe scripts\langflow_setup.py --test` â†’ creates the 8 flows `AURA-V <Role>` from the template.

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

1. **Overview tab** - architecture: CV â†’ incidents â†’ dynamic agent team â†’ MCP tools / A2A verifier.
2. **Live** â†’ fire clip â†’ boxes + tracks, incident opens at 0.2 s, team forms, conversation streams in.
3. **Agent Room** â†’ team graph (red dashed = A2A). Risk says HIGH from policy, Verification (over A2A)
   says **REFUTED - fireplace**, Response downgrades to LOW. Open the Agent Card link in the sidebar.
4. **Report** â†’ Markdown report with event/frame citations + evidence frames + alerts.
5. **Evaluation** â†’ detector metrics, incident detection table, dynamic vs fixed vs single comparison.
6. **Webcam** â†’ a teammate lies down on the floor (fall) or holds up a phone showing a knife picture.
   Turn on **ðŸ—£ï¸ Live captions** (the VLM describes the scene every few seconds without pausing the video),
   or press **ðŸ“ Describe scene** to caption the current frame.

## Known limitations (be upfront about these)

- The `accident` class is the weakest: on the dashcam clip it missed the real collision (~5.5 s) and fired
  13 s later on a pedestrian; verification correctly found no collision in those frames, so the incident was
  missed rather than wrongly alarmed. Frame-level detection cannot see an event it never boxes.
- Free API tiers are rate-limited (NIM ~40 req/min) and latency varies; a 30 s timeout falls back to Gemini.
- Evaluation set is small; numbers show the method, not statistically strong results.
