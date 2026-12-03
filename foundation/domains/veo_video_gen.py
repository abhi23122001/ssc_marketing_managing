"""Opt-in Gemini Veo long-running video generation transport."""
from __future__ import annotations
import json
import os
import re
import urllib.request

BASE = "https://generativelanguage.googleapis.com/v1beta/"

def _request(path, payload=None):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if os.environ.get("SHAH_VEO_ENABLED") != "1" or not key:
        raise RuntimeError("Veo is disabled or not configured")
    req = urllib.request.Request(BASE + path,
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.loads(response.read(2 * 1024 * 1024))

def start_video(prompt, aspect_ratio="9:16", *, approve_paid=False):
    """Submit exactly one explicitly authorized generation; never auto-retry."""
    if approve_paid is not True:
        raise PermissionError("Explicit paid generation approval required")
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 3000:
        raise ValueError("Prompt must contain 1–3000 characters")
    if aspect_ratio not in ("9:16", "16:9"):
        raise ValueError("Unsupported aspect ratio")
    model = os.environ.get("SHAH_VEO_MODEL", "")
    if not re.fullmatch(r"veo-3[a-zA-Z0-9.\-]*", model):
        raise RuntimeError("Configure an available Veo 3 model")
    result = _request("models/" + model + ":predictLongRunning", {
        "instances": [{"prompt": prompt.strip()}],
        "parameters": {"aspectRatio": aspect_ratio, "sampleCount": 1}
    })
    name = result.get("name", "")
    if not re.fullmatch(r"models/veo-3[a-zA-Z0-9.\-]*/operations/[a-zA-Z0-9_\-]+", name):
        raise RuntimeError("Provider did not return a recognized operation")
    return {"operation": name, "status": "submitted"}

def poll_video(operation):
    if not re.fullmatch(r"models/veo-3[a-zA-Z0-9.\-]*/operations/[a-zA-Z0-9_\-]+", operation):
        raise ValueError("Invalid operation")
    result = _request(operation)
    if result.get("error"):
        return {"status": "failed"}
    if not result.get("done"):
        return {"status": "processing"}
    samples = result.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples", [])
    return {"status": "ready" if samples else "no_video", "samples": samples}
