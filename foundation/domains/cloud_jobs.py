"""Durable reel queue for a single cloud worker. No automatic retry of interrupted work."""
import json
import sqlite3
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat()

def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS studio_cloud_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT NOT NULL,
        actor_id INTEGER NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL,
        result TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )""")
    conn.commit()

def enqueue(store, workspace_id, actor_id, clips, audio_asset_id=None, voice_asset_id=None, subtitle_srt="", logo_asset_id=None):
    if not isinstance(clips,list) or not 1<=len(clips)<=20:
        raise ValueError("Provide 1 to 20 clips")
    payload=json.dumps({"clips":clips,"audio_asset_id":audio_asset_id,"voice_asset_id":voice_asset_id,"subtitle_srt":subtitle_srt,"logo_asset_id":logo_asset_id},ensure_ascii=False)
    if len(payload)>64000:
        raise ValueError("Job payload too large")
    ensure(store.conn)
    cur=store.conn.execute("INSERT INTO studio_cloud_jobs(workspace_id,actor_id,payload,status,created_at,updated_at) VALUES(?,?,?,'queued',?,?)",(workspace_id,actor_id,payload,now(),now()))
    store.conn.commit()
    return {"ok":True,"job_id":cur.lastrowid,"status":"queued"}

def status(store, workspace_id, job_id):
    ensure(store.conn)
    row=store.conn.execute("SELECT id,status,result,created_at,updated_at FROM studio_cloud_jobs WHERE id=? AND workspace_id=?",(job_id,workspace_id)).fetchone()
    if row is None:
        raise ValueError("Job not found")
    return {"ok":True,"job_id":row[0],"status":row[1],"result":json.loads(row[2]) if row[2] else None,"created_at":row[3],"updated_at":row[4]}

def run_one(store):
    from .ai_video_gen import render_media_reel
    ensure(store.conn)
    row=store.conn.execute("SELECT id,workspace_id,payload FROM studio_cloud_jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
    if row is None:
        return False
    job_id,workspace_id,payload=row
    cur=store.conn.execute("UPDATE studio_cloud_jobs SET status='running',updated_at=? WHERE id=? AND status='queued'",(now(),job_id))
    store.conn.commit()
    if cur.rowcount!=1:
        return False
    try:
        data=json.loads(payload)
        result=render_media_reel(store,workspace_id,data["clips"],audio_asset_id=data.get("audio_asset_id"),voice_asset_id=data.get("voice_asset_id"),subtitle_srt=data.get("subtitle_srt",""),logo_asset_id=data.get("logo_asset_id"))
        state="completed" if result.get("ok") else "failed"
    except Exception:
        result={"ok":False,"error":"Rendering failed; inspect server logs"}
        state="failed"
    store.conn.execute("UPDATE studio_cloud_jobs SET status=?,result=?,updated_at=? WHERE id=?",(state,json.dumps(result),now(),job_id))
    store.conn.commit()
    return True
