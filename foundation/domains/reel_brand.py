"""Workspace-specific reel branding defaults."""
import re
from pathlib import Path
from ..config import project_root

def ensure(store):
    store.conn.execute("""CREATE TABLE IF NOT EXISTS studio_reel_brands (
        workspace_id TEXT PRIMARY KEY, logo_asset_id INTEGER,
        brand_name TEXT NOT NULL, primary_color TEXT NOT NULL,
        secondary_color TEXT NOT NULL
    )""")
    store.conn.commit()

def get_brand(store, workspace_id):
    ensure(store)
    row=store.conn.execute("SELECT logo_asset_id,brand_name,primary_color,secondary_color FROM studio_reel_brands WHERE workspace_id=?",(workspace_id,)).fetchone()
    if not row:
        return {"ok":True,"logo_asset_id":None,"brand_name":"","primary_color":"#18364C","secondary_color":"#FFFFFF"}
    return {"ok":True,**dict(zip(("logo_asset_id","brand_name","primary_color","secondary_color"),row))}

def save_brand(store,workspace_id,data):
    ensure(store)
    name=str(data.get("brand_name","")).strip()
    primary=str(data.get("primary_color",""))
    secondary=str(data.get("secondary_color",""))
    if not 1<=len(name)<=100 or not all(re.fullmatch(r"#[0-9a-fA-F]{6}",c) for c in (primary,secondary)):
        raise ValueError("Invalid brand name or colors")
    logo=data.get("logo_asset_id")
    if logo is not None:
        logo=int(logo)
        row=store.conn.execute("SELECT filename,file_type FROM social_media_assets WHERE id=? AND workspace_id=?",(logo,workspace_id)).fetchone()
        root=project_root().resolve()
        if not row or row[1]!="image":
            raise ValueError("Select a workspace image")
        p=(root/row[0]).resolve()
        if not p.is_relative_to(root/"data") or not p.is_file() or p.suffix.lower() not in (".png",".jpg",".jpeg") or p.stat().st_size>8000000:
            raise ValueError("Invalid logo file")
    store.conn.execute("""INSERT INTO studio_reel_brands(workspace_id,logo_asset_id,brand_name,primary_color,secondary_color) VALUES(?,?,?,?,?)
        ON CONFLICT(workspace_id) DO UPDATE SET logo_asset_id=excluded.logo_asset_id,brand_name=excluded.brand_name,primary_color=excluded.primary_color,secondary_color=excluded.secondary_color""",(workspace_id,logo,name,primary,secondary))
    store.conn.commit()
    return get_brand(store,workspace_id)
