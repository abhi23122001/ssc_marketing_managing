"""Consistent database snapshots. Run restore only with application stopped."""
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

def verify(path):
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
            raise RuntimeError("Database integrity check failed")

def snapshot(source, destination):
    source,destination=Path(source).resolve(),Path(destination).resolve()
    if not source.is_file() or destination.exists() or source==destination:
        raise ValueError("Existing source and new destination required")
    destination.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=destination.parent,suffix=".sqlite")
    os.close(fd)
    temp=Path(name)
    try:
        with sqlite3.connect(source.as_uri()+"?mode=ro",uri=True) as src, sqlite3.connect(temp) as dst:
            src.backup(dst,pages=128,sleep=0.1)
        verify(temp)
        digest=hashlib.sha256()
        with temp.open("rb") as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b""):
                digest.update(chunk)
        # Exclusive publication prevents overwriting an existing backup.
        os.link(temp,destination)
        return {"file":str(destination),"sha256":digest.hexdigest(),"bytes":destination.stat().st_size,"created_at":datetime.now(timezone.utc).isoformat()}
    finally:
        temp.unlink(missing_ok=True)

def restore_new(source,destination):
    verify(source)
    dest=Path(destination)
    if any(Path(str(dest)+suffix).exists() for suffix in ("","-wal","-shm")):
        raise ValueError("Restore requires an unused destination; never overwrite live data")
    return snapshot(source,dest)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["backup","restore-new"])
    parser.add_argument("source")
    parser.add_argument("destination")
    args=parser.parse_args()
    print(json.dumps((snapshot if args.action=="backup" else restore_new)(args.source,args.destination)))
