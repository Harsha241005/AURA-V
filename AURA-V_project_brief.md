# AURA-V: Project Brief (for planning)

**Title:** MCP and A2A-Based Multi-Agent Architecture for Visual Incident Reasoning and Response
**Short name:** AURA-V (Autonomous Visual Incident Reasoning and Response Network)

## 1. What the project is
AURA-V is a multi-agent AI system that watches visual input (images or video), detects incidents such as fire, accidents, falls or weapons, reasons about what is happening, and produces an explainable, evidence-backed response. It combines computer vision (detection and tracking) with large language models (reasoning, coordination, reporting).

## 2. Core idea
Instead of one monolithic model, a team of specialised agents cooperates on each incident:
- **MCP (Model Context Protocol)** gives agents standard access to tools (detectors, trackers, captioners, databases, alerting).
- **A2A (Agent-to-Agent communication)** lets agents talk to each other, hand off work and form teams dynamically depending on the incident type.

## 3. What the LLM does
1. Incident-level reasoning and narrative synthesis
2. Powering the specialised agents
3. Driving tool use through MCP
4. Enabling A2A communication between agents
5. Supporting dynamic team formation
6. Generating evidence-grounded final reports

## 4. What the computer vision side does
- Detect and track incident-relevant objects and events in images or video
- Optionally caption or describe scenes with a vision-language model
- Supply visual evidence (frames, boxes, tracks, captions) to the agents

## 5. Key concepts and terms
MCP, A2A, multi-agent coordination, dynamic team formation, tool orchestration, explainability, evidence grounding, vision-language models.

## 6. Academic context
- One project submitted for two university courses: **CS3235 (Working with Large Language Models)** and **Computer Vision**.
- Work must be split equally between the LLM part and the CV part in every phase.

## 7. What I want from you (Claude Code)
Plan the execution of this project from scratch. Please:
1. Ask me any clarifying questions you need before planning (keep them few and high-value).
2. Propose a **4-phase roadmap**, with each phase split equally between LLM tasks and CV tasks, plus clear milestones and outputs per phase.
3. Recommend an architecture (agents, their roles, tools exposed over MCP, A2A message flow) and justify it.
4. Compare tech options for the open decisions below, with trade-offs, and recommend one.
5. Define an evaluation plan covering detection quality, reasoning and report quality, and end-to-end incident handling.
6. List risks and fallbacks, and a realistic daily or weekly work cadence.

## 8. Open decisions (to settle during planning)
- Agent framework or orchestration tool, and whether to use a visual builder or code
- Which LLMs and VLMs to use, hosted or local, and per-agent or shared
- Which incident types to support, and how general the scope should be
- Detection and tracking approach, datasets, and training setup
- User interface and demo format
- Compute and budget limits (to confirm with me)