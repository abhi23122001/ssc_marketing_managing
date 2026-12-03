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


def ensure_jobs(store):
    store.conn.execute("""CREATE TABLE IF NOT EXISTS studio_veo_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        workspace_id TEXT NOT NULL,
        actor_id INTEGER NOT NULL,
        prompt TEXT NOT NULL,
        aspect_ratio TEXT NOT NULL,
        operation TEXT UNIQUE,
        status TEXT NOT NULL DEFAULT 'submitting',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""")
    store.conn.commit()

def submit_job(store, workspace_id, actor_id, prompt, aspect_ratio, approve_paid):
    if approve_paid is not True:
        raise PermissionError("Explicit paid generation approval required")
    ensure_jobs(store)
    cur = store.conn.execute(
        "INSERT INTO studio_veo_jobs(workspace_id,actor_id,prompt,aspect_ratio) VALUES(?,?,?,?)",
        (workspace_id,actor_id,prompt,aspect_ratio))
    job_id = cur.lastrowid
    store.conn.commit()
    try:
        result = start_video(prompt, aspect_ratio, approve_paid=True)
    except Exception:
        # A transport failure may occur after provider acceptance; do not retry automatically.
        store.conn.execute("UPDATE studio_veo_jobs SET status='submission_unconfirmed' WHERE id=?", (job_id,))
        store.conn.commit()
        raise
    store.conn.execute("UPDATE studio_veo_jobs SET operation=?,status='submitted' WHERE id=?", (result["operation"],job_id))
    store.conn.commit()
    return {"job_id":job_id,"status":"submitted"}

def job_status(store, workspace_id, job_id):
    ensure_jobs(store)
    job = store.fetchone("SELECT * FROM studio_veo_jobs WHERE id=? AND workspace_id=?", (job_id,workspace_id))
    if not job:
        raise LookupError("Video job not found")
    if not job["operation"]:
        return {"job_id":job_id,"status":job["status"]}
    result = poll_video(job["operation"])
    store.conn.execute("UPDATE studio_veo_jobs SET status=? WHERE id=?", (result["status"],job_id))
    store.conn.commit()
    # Provider download URLs are kept server-side.
    return {"job_id":job_id,"status":result["status"]}
