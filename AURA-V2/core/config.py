"""Central configuration for AURA-V. Values come from .env so keys never live in code."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

# Paths
MODELS_DIR = ROOT / "models"
DATA_DIR = ROOT / "data"
EVIDENCE_DIR = DATA_DIR / "evidence"
DB_PATH = DATA_DIR / "aura.db"
PROMPTS_DIR = ROOT / "prompts"
POLICIES_PATH = DATA_DIR / "policies.json"

# Vision models
DETECTOR_PT = MODELS_DIR / "aura_v_y11s_800_e100_best.pt"
DETECTOR_OV = MODELS_DIR / "aura_v_y11s_800_e100_best_openvino_model"
POSE_PT = MODELS_DIR / "yolo11n-pose.pt"
POSE_OV = MODELS_DIR / "yolo11n-pose_openvino_model"
POSE_EVERY = int(os.getenv("POSE_EVERY", "2"))  # run pose on every Nth processed frame, reuse in between
DETECT_IMGSZ = int(os.getenv("DETECT_IMGSZ", "640"))
DETECT_CONF = float(os.getenv("DETECT_CONF", "0.35"))

# LLM / VLM providers (NVIDIA NIM primary, Gemini backup)
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
NIM_LLM_MODEL = os.getenv("NIM_LLM_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
NIM_VLM_MODEL = os.getenv("NIM_VLM_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
# Nemotron 3.5 reasons by default (15-30 s per call); off gives ~0.6 s with the same JSON quality
NIM_ENABLE_THINKING = os.getenv("NIM_ENABLE_THINKING", "0") == "1"
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "45"))
VLM_TIMEOUT_S = float(os.getenv("VLM_TIMEOUT_S", "90"))
# second NIM text model (same free key) tried before Gemini, whose free tier is only 20 requests/day
NIM_BACKUP_LLM_MODEL = os.getenv("NIM_BACKUP_LLM_MODEL", "openai/gpt-oss-20b")

# Agent backend: "langflow" runs each agent as a Langflow flow, "direct" calls the LLM from Python
VERSION = "2"
AGENT_BACKEND = os.getenv("AGENT_BACKEND", "direct")
FLOW_PREFIX = os.getenv("FLOW_PREFIX", "AURA-V2")   # Langflow flows are named "<prefix> <Role>"
LANGFLOW_URL = os.getenv("LANGFLOW_URL", "http://127.0.0.1:7860")
LANGFLOW_API_KEY = os.getenv("LANGFLOW_API_KEY", "")

# Service ports
MCP_HOST = "127.0.0.1"
MCP_PORT = int(os.getenv("MCP_PORT", "8200"))
A2A_VERIFIER_PORT = int(os.getenv("A2A_VERIFIER_PORT", "9101"))

INCIDENT_TYPES = ("fire", "smoke", "accident", "fall", "gun", "knife")
