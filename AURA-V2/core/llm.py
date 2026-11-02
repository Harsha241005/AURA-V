"""LLM and VLM calls with NVIDIA NIM as primary and Gemini as automatic backup.

Every call records provider, latency and token usage in USAGE so the evaluation can
compare single-agent, fixed-pipeline and dynamic-team runs on cost and speed.
"""
import base64
import json
import os
import re
import time
from pathlib import Path

from core import config

USAGE = []  # one dict per call: provider, model, kind, latency_s, prompt_tokens, completion_tokens
CURRENT_INCIDENT = None  # set by whoever is working on an incident, so its model calls can be counted exactly

_nim = None
_gemini = None


def _nim_client():
    global _nim
    if _nim is None:
        from openai import OpenAI
        # short timeout, no retries: a slow free-tier queue falls through to Gemini instead of stalling the demo
        _nim = OpenAI(base_url=config.NVIDIA_BASE_URL, api_key=config.NVIDIA_API_KEY,
                      timeout=config.LLM_TIMEOUT_S, max_retries=0)
    return _nim


def _gemini_client():
    global _gemini
    if _gemini is None:
        from google import genai
        _gemini = genai.Client(api_key=config.GEMINI_API_KEY)
    return _gemini


def _GEMINI_THINKING():
    """Gemini 3.x thinks a lot by default (~50 s per call); low thinking keeps the backup fast enough for a demo."""
    from google.genai import types
    return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)


def _record(provider, model, kind, start, prompt_tokens=0, completion_tokens=0):
    entry = {
        "provider": provider, "model": model, "kind": kind,
        "latency_s": round(time.perf_counter() - start, 2),
        "prompt_tokens": prompt_tokens or 0, "completion_tokens": completion_tokens or 0,
    }
    USAGE.append(entry)
    try:  # shared log so calls made inside the MCP server / A2A verifier processes are counted too
        from core import db
        db.execute("INSERT INTO llm_usage (ts, process, provider, model, kind, latency_s, prompt_tokens, completion_tokens, "
                   "incident_id) VALUES (?,?,?,?,?,?,?,?,?)",
                   (time.time(), str(os.getpid()), provider, model, kind, entry["latency_s"],
                    entry["prompt_tokens"], entry["completion_tokens"], CURRENT_INCIDENT))
    except Exception:
        pass


def _strip_think(text):
    """Reasoning models (e.g. Cosmos Reason) may wrap their thoughts in <think> tags."""
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def _image_b64(path):
    return base64.b64encode(Path(path).read_bytes()).decode()


# ---------------------------------------------------------------- text LLM

def _chat_nim(system, user, temperature, model=None):
    model = model or config.NIM_LLM_MODEL
    start = time.perf_counter()
    extra = {"chat_template_kwargs": {"enable_thinking": config.NIM_ENABLE_THINKING}} if "nemotron" in model else {}
    resp = _nim_client().chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature, max_tokens=2500, extra_body=extra,
    )
    u = resp.usage
    _record("nim", model, "llm", start, u and u.prompt_tokens, u and u.completion_tokens)
    answer = resp.choices[0].message.content or ""
    if not _strip_think(answer):
        raise RuntimeError(f"empty answer from {model} (finish_reason={resp.choices[0].finish_reason})")
    return answer


def _chat_gemini(system, user, temperature):
    from google.genai import types
    start = time.perf_counter()
    resp = _gemini_client().models.generate_content(
        model=config.GEMINI_MODEL, contents=user,
        # thinking tokens count against max_output_tokens, so leave generous headroom
        config=types.GenerateContentConfig(system_instruction=system, temperature=temperature, max_output_tokens=4000,
                                           thinking_config=_GEMINI_THINKING()),
    )
    u = resp.usage_metadata
    _record("gemini", config.GEMINI_MODEL, "llm", start, u and u.prompt_token_count, u and u.candidates_token_count)
    return resp.text


def chat(system, user, temperature=0.2, _retry=True):
    """Return the model's text reply. Falls back to Gemini if NIM fails or has no key.
    If both fail (e.g. a short network drop), waits once and tries the whole chain again."""
    try:
        return _chat_once(system, user, temperature)
    except RuntimeError:
        if not _retry:
            raise
        time.sleep(RETRY_WAIT_S)
        return _chat_once(system, user, temperature)


RETRY_WAIT_S = 8


def _chat_once(system, user, temperature):
    errors = []
    if config.NVIDIA_API_KEY:
        for model in (config.NIM_LLM_MODEL, config.NIM_BACKUP_LLM_MODEL):  # primary, then backup NIM model
            try:
                return _strip_think(_chat_nim(system, user, temperature, model))
            except Exception as e:  # rate limit, outage, slow queue, bad model id
                errors.append(f"nim[{model.split('/')[-1]}]: {e}")
    if config.GEMINI_API_KEY:
        try:
            return _strip_think(_chat_gemini(system, user, temperature))
        except Exception as e:
            errors.append(f"gemini: {e}")
    raise RuntimeError("All LLM providers failed: " + " | ".join(errors or ["no API keys set in .env"]))


def chat_json(system, user, temperature=0.1):
    """Like chat() but parses the first JSON object in the reply."""
    text = chat(system + "\n\nReply with ONE valid JSON object only. No markdown fences.", user, temperature)
    return parse_json(text)


def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if match:
            return json.loads(match.group(0))
        raise


# ---------------------------------------------------------------- vision LLM

def _vlm_nim(images, prompt):
    start = time.perf_counter()
    content = [{"type": "text", "text": prompt}]
    content += [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_image_b64(p)}"}} for p in images]
    resp = _nim_client().with_options(timeout=config.VLM_TIMEOUT_S).chat.completions.create(
        model=config.NIM_VLM_MODEL, messages=[{"role": "user", "content": content}],
        # the VL model reasons before answering; with 800 tokens the reasoning used them all and the answer came back empty
        temperature=0.0, max_tokens=3000,
    )
    u = resp.usage
    _record("nim", config.NIM_VLM_MODEL, "vlm", start, u and u.prompt_tokens, u and u.completion_tokens)
    answer = resp.choices[0].message.content or ""
    if not _strip_think(answer):
        raise RuntimeError(f"empty VLM answer (finish_reason={resp.choices[0].finish_reason})")  # -> Gemini fallback
    return answer


def _vlm_gemini(images, prompt):
    from google.genai import types
    start = time.perf_counter()
    parts = [types.Part.from_bytes(data=Path(p).read_bytes(), mime_type="image/jpeg") for p in images] + [prompt]
    resp = _gemini_client().models.generate_content(
        model=config.GEMINI_MODEL, contents=parts,
        config=types.GenerateContentConfig(temperature=0.0, thinking_config=_GEMINI_THINKING()),
    )
    u = resp.usage_metadata
    _record("gemini", config.GEMINI_MODEL, "vlm", start, u and u.prompt_token_count, u and u.candidates_token_count)
    return resp.text


def vlm(images, prompt):
    """Ask a vision-language model about one or more evidence frames (JPEG paths). Retries once like chat()."""
    images = [p for p in images if Path(p).exists()][:4]
    if not images:
        return "No evidence frames available."
    try:
        return _vlm_once(images, prompt)
    except RuntimeError:
        time.sleep(RETRY_WAIT_S)
        return _vlm_once(images, prompt)


def _vlm_once(images, prompt):
    errors = []
    if config.NVIDIA_API_KEY:
        try:
            return _strip_think(_vlm_nim(images, prompt))
        except Exception as e:
            errors.append(f"nim: {e}")
    if config.GEMINI_API_KEY:
        try:
            return _strip_think(_vlm_gemini(images, prompt))
        except Exception as e:
            errors.append(f"gemini: {e}")
    raise RuntimeError("All VLM providers failed: " + " | ".join(errors or ["no API keys set in .env"]))
