# AURA-V — Autonomous Visual Incident Reasoning & Response Network

**MCP and A2A-Based Multi-Agent Architecture for Visual Incident Reasoning and Response**
Course project for **CS3235 Working with Large Language Models** and **Computer Vision** (RV University, Semester 7).

AURA-V watches video (clips or a webcam), detects incidents — fire/smoke, falls, guns, knives and vehicle accidents —
with a fine-tuned YOLO11s detector, ByteTrack tracking and a pose-based fall check, and then lets a team of LLM agents
investigate each incident. Agents use tools through the **Model Context Protocol (MCP)**; the Verification agent is a
separate service reached over the **Agent-to-Agent (A2A)** protocol. The result is an evidence-grounded report and an alert.

## Repository layout

| Path | What it is |
|---|---|
| [`AURA-V2/`](AURA-V2/) | **Final version** — adds the cautious verifier, the deterministic reality check, verification for every alert and exact cost measurement. Start here. |
| [`AURA-V/`](AURA-V/) | Version 1 — the first complete system, kept for comparison. |
| `AURA-V_Report.pdf` | Project report and presentation guide (25 pages). |
| `AURA-V_Project_Report.pdf` | Earlier summary report (architecture, development log, V1 vs V2). |
| `AURA-V_project_brief.md`, `CV and LLM.txt` | Original project brief and idea document. |

## Quick start (AURA-V2, Windows)

```powershell
cd AURA-V2
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env        # then add NVIDIA_API_KEY (and optionally GEMINI_API_KEY)
.\run_demo.ps1                # MCP :8200, A2A verifier :9101, dashboard http://localhost:8502
```

See [`AURA-V2/README.md`](AURA-V2/README.md) for details and results.

## Not included in this repository

- **API keys** — `.env` files are excluded; use `.env.example`.
- **Demo / evaluation videos** — third-party clips with unknown licences, some larger than GitHub's 100 MB limit.
  They are stored on Google Drive: **[AURA-V demo videos](https://drive.google.com/drive/folders/1X20bPVja8KE1jKrw0ugkQgA13Sed_4Jz?usp=sharing)**.
  `eval/clips/labels.csv` and `AURA-V2/docs/clip_sources.json` record what each clip was. Download them into
  `AURA-V2/eval/clips/<category>/` (same folder names as in `labels.csv`) to run the demo or the evaluation.
- **Generated data** — local database, evidence frames, captions and logs (recreated when the system runs).
- **Training data and the Kaggle training notebook** — not part of this repository (see the report's "Gaps" section).
