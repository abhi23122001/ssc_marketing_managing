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

def start_video(prompt, aspect_ratio="9:16", *, approve_paid=False, image=None):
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
    instance = {"prompt": prompt.strip()}
    if image is not None:
        instance["image"] = image
    result = _request("models/" + model + ":predictLongRunning", {
        "instances": [instance],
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

def submit_job(store, workspace_id, actor_id, prompt, aspect_ratio, approve_paid, image_asset_id=None):
    if approve_paid is not True:
        raise PermissionError("Explicit paid generation approval required")
    image = load_reference_image(store, workspace_id, image_asset_id) if image_asset_id is not None else None
    ensure_jobs(store)
    cur = store.conn.execute(
        "INSERT INTO studio_veo_jobs(workspace_id,actor_id,prompt,aspect_ratio) VALUES(?,?,?,?)",
        (workspace_id,actor_id,prompt,aspect_ratio))
    job_id = cur.lastrowid
    store.conn.commit()
    try:
        result = start_video(prompt, aspect_ratio, approve_paid=True, image=image)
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


def import_job_video(store, workspace_id, job_id):
    """Import a completed provider video without submitting a new generation."""
    import hashlib
    import subprocess
    import shutil
    import uuid
    from pathlib import Path
    from urllib.parse import urlsplit
    from ..config import project_root
    ensure_jobs(store)
    job = store.conn.execute("SELECT operation,status FROM studio_veo_jobs WHERE id=? AND workspace_id=?", (job_id,workspace_id)).fetchone()
    if not job or not job[0]:
        raise LookupError("Video job unavailable")
    existing = store.conn.execute("SELECT id FROM social_media_assets WHERE workspace_id=? AND filename=?", (workspace_id, f"data/m19_output/veo_job_{job_id}.mp4")).fetchone()
    if existing:
        return {"asset_id":existing[0],"status":"imported"}
    result = poll_video(job[0])
    if result["status"] != "ready":
        raise RuntimeError("Video is not ready")
    uri = result["samples"][0].get("video", {}).get("uri", "")
    def validate_url(url):
        p = urlsplit(url)
        if p.scheme != "https" or p.hostname != "generativelanguage.googleapis.com" or p.username or p.password or p.port not in (None,443):
            raise ValueError("Untrusted provider download URL")
    validate_url(uri)
    class SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            validate_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    root = Path(project_root()).resolve()
    folder = root / "data" / "m19_output"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"veo_job_{job_id}.mp4"
    temp = folder / (uuid.uuid4().hex + ".mp4")
    digest = hashlib.sha256()
    try:
        req = urllib.request.Request(uri, headers={"x-goog-api-key":os.environ["GEMINI_API_KEY"]})
        with urllib.request.build_opener(SafeRedirect()).open(req,timeout=60) as response, temp.open("xb") as out:
            size = 0
            while True:
                chunk = response.read(1024*1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 250*1024*1024:
                    raise ValueError("Video exceeds import size limit")
                digest.update(chunk)
                out.write(chunk)
        probe = subprocess.run([shutil.which("ffprobe") or "ffprobe","-v","error","-show_streams","-show_format","-of","json",str(temp)],capture_output=True,timeout=30,check=True)
        meta = json.loads(probe.stdout)
        video = next(s for s in meta["streams"] if s["codec_type"] == "video")
        duration = float(meta["format"]["duration"])
        if not 0 < duration <= 120:
            raise ValueError("Invalid video duration")
        store.conn.execute("BEGIN IMMEDIATE")
        try:
            existing = store.conn.execute("SELECT id FROM social_media_assets WHERE workspace_id=? AND filename=?", (workspace_id,target.relative_to(root).as_posix())).fetchone()
            if existing:
                store.conn.commit()
                return {"asset_id":existing[0],"status":"imported"}
            temp.replace(target)
            cur = store.conn.execute("INSERT INTO social_media_assets (workspace_id,filename,file_type,content_type,duration_seconds,resolution,frame_rate,has_audio,checksum,status,thumb_url) VALUES (?,?,'video','video/mp4',?,?,?,?,?,'ready','')",(workspace_id,target.relative_to(root).as_posix(),duration,f'{video["width"]}x{video["height"]}',video.get("avg_frame_rate",""),int(any(s["codec_type"]=="audio" for s in meta["streams"])),digest.hexdigest()[:16]))
            store.conn.execute("UPDATE studio_veo_jobs SET status='imported' WHERE id=? AND workspace_id=?",(job_id,workspace_id))
            store.conn.commit()
            return {"asset_id":cur.lastrowid,"status":"imported"}
        except Exception:
            store.conn.rollback()
            raise
    finally:
        temp.unlink(missing_ok=True)


def load_reference_image(store, workspace_id, asset_id):
    import base64
    from pathlib import Path
    row = store.conn.execute("SELECT filename FROM social_media_assets WHERE id=? AND workspace_id=? AND file_type='image'", (int(asset_id),workspace_id)).fetchone()
    if not row:
        raise LookupError("Reference image not found")
    root = Path(__file__).resolve().parents[2]
    path = (root / row[0]).resolve()
    if not path.is_relative_to(root / "data") or not path.is_file():
        raise ValueError("Invalid reference image path")
    with path.open("rb") as stream:
        raw = stream.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:
        raise ValueError("Reference image exceeds 8 MB")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif raw.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        raise ValueError("Reference image must be PNG or JPEG")
    return {"bytesBase64Encoded":base64.b64encode(raw).decode("ascii"),"mimeType":mime}
