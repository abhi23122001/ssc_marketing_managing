# -*- coding: utf-8 -*-
"""SHAH GROUP AI OS — opt-in Gemini image generation and media library integration."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
import urllib.error
import uuid
from xml.sax.saxutils import escape
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..config import project_root
from ..store import Store

KOLKATA_TZ = timezone(timedelta(hours=5, minutes=30))
MEDIA_OUTPUT_DIR = os.path.join(os.getcwd(), "data", "m19_output")

STYLE_PRESETS = {
    "surveying_dgps": {
        "label": "DGPS & Land Surveying",
        "keywords": "high-precision DGPS GNSS receiver antenna mounted on carbon fiber tripod, Survey of India benchmark pillar, professional civil surveyor in safety neon jacket looking at handheld controller, open topography landscape, vivid colors, photorealistic 8k, architectural digest photography"
    },
    "drone_lidar": {
        "label": "Aerial Drone & LiDAR",
        "keywords": "advanced industrial hexacopter drone equipped with LiDAR scanner surveying a large highway infrastructure corridor, point cloud laser beams, 3D elevation contour mapping overlay, golden hour atmospheric sunlight, hyper-detailed"
    },
    "civil_infra": {
        "label": "Civil Infrastructure & Earthworks",
        "keywords": "large infrastructure construction site, hydraulic crawler excavator digging foundation embankment, heavy compaction road roller, MoRTH compliant highway sub-base, civil engineers reviewing engineering blueprints"
    },
    "highway_paving": {
        "label": "Highway Paving & Geometric Alignment",
        "keywords": "modern multi-lane national expressway under construction, sensor-guided asphalt paving machine, pristine geometric curves, fresh blacktop bitumen, road marking demarcation, scenic central India backdrop"
    },
    "corporate_branding": {
        "label": "Corporate Tech & Brand Graphic",
        "keywords": "modern corporate engineering graphic, sleek geometric lines, deep navy blue and cyan holographic accents, high-end business presentation aesthetic, sharp typography, minimalist layout"
    }
}

ASPECT_RATIOS = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080)
}


def enhance_prompt(prompt: str, style_key: str = "surveying_dgps", workspace_id: str = "SSC") -> str:
    """Enhances a user brief with domain-specific engineering and artistic parameters."""
    style = STYLE_PRESETS.get(style_key, STYLE_PRESETS["surveying_dgps"])
    company_name = "Shah Surveyors & Consultancy" if workspace_id == "SSC" else "Shah Infra Developers"
    
    clean_p = prompt.strip()
    enhanced = f"{clean_p}, {style['keywords']}, professional quality for {company_name}, masterwork composition, hyperrealistic, 4k sharp focus"
    return enhanced


def generate_offline_svg_image(prompt: str, style_key: str, width: int, height: int, workspace_id: str) -> bytes:
    """Generates an offline SVG/PNG fallback image when external internet is unreachable."""
    bg_gradient_start = "#0b1120"
    bg_gradient_end = "#1e293b"
    accent = "#38bdf8" if workspace_id == "SSC" else "#14b8a6"
    title_text = escape(prompt[:45] + ("..." if len(prompt) > 45 else ""))
    brand = "SHAH SURVEYORS & CONSULTANCY" if workspace_id == "SSC" else "SHAH INFRA DEVELOPERS"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
      <defs>
        <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="{bg_gradient_start}"/>
          <stop offset="100%" stop-color="{bg_gradient_end}"/>
        </linearGradient>
        <linearGradient id="accentGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="{accent}"/>
          <stop offset="100%" stop-color="#818cf8"/>
        </linearGradient>
      </defs>
      <rect width="{width}" height="{height}" fill="url(#bg)"/>
      <circle cx="{width*0.8}" cy="{height*0.2}" r="{min(width, height)*0.25}" fill="{accent}" opacity="0.08"/>
      <circle cx="{width*0.2}" cy="{height*0.8}" r="{min(width, height)*0.35}" fill="{accent}" opacity="0.05"/>
      <rect x="0" y="0" width="{width}" height="14" fill="url(#accentGrad)"/>
      
      <rect x="60" y="60" width="220" height="34" rx="17" fill="{accent}" fill-opacity="0.15" stroke="{accent}" stroke-width="1.5"/>
      <text x="170" y="82" fill="{accent}" font-family="Arial, sans-serif" font-size="13" font-weight="bold" text-anchor="middle">{brand}</text>
      
      <g transform="translate({width/2}, {height*0.45})">
        <circle cx="0" cy="0" r="70" fill="none" stroke="{accent}" stroke-width="3" stroke-dasharray="8 6"/>
        <line x1="-90" y1="0" x2="90" y2="0" stroke="{accent}" stroke-width="2" opacity="0.7"/>
        <line x1="0" y1="-90" x2="0" y2="90" stroke="{accent}" stroke-width="2" opacity="0.7"/>
        <circle cx="0" cy="0" r="12" fill="{accent}"/>
      </g>
      
      <text x="{width/2}" y="{height*0.65}" fill="#f8fafc" font-family="Arial, sans-serif" font-size="{int(min(width, height)*0.038)}" font-weight="bold" text-anchor="middle">
        {title_text}
      </text>
      
      <text x="{width/2}" y="{height*0.72}" fill="#94a3b8" font-family="Arial, sans-serif" font-size="{int(min(width, height)*0.024)}" text-anchor="middle">
        Precision Engineering Visual &bull; {STYLE_PRESETS.get(style_key, {}).get('label', 'Engineering')}
      </text>
      
      <rect x="60" y="{height-80}" width="{width-120}" height="1" fill="#334155"/>
      <text x="60" y="{height-45}" fill="#64748b" font-family="Arial, sans-serif" font-size="14">SHAH Group AI OS &bull; Social Creative Studio</text>
      <text x="{width-60}" y="{height-45}" fill="{accent}" font-family="Arial, sans-serif" font-size="14" font-weight="bold" text-anchor="end">Verified Local Generation</text>
    </svg>"""
    return svg.encode("utf-8")


def generate_ai_image(
    store: Store,
    prompt: str,
    workspace_id: str = "SSC",
    aspect_ratio: str = "1:1",
    style_key: str = "surveying_dgps",
    save_to_library: bool = True
) -> Dict[str, Any]:
    """Generate a real Gemini image; return an explicit error on failure."""
    os.makedirs(MEDIA_OUTPUT_DIR, exist_ok=True)
    t0 = time.time()
    
    width, height = ASPECT_RATIOS.get(aspect_ratio, (1080, 1080))
    enhanced = enhance_prompt(prompt, style_key, workspace_id)
    
    ts = int(time.time())
    seed = random.randint(100000, 999999)
    filename = f"ai_img_{workspace_id}_{seed}_{ts}.png"
    out_path = os.path.join(MEDIA_OUTPUT_DIR, filename)

    provider_used = "pollinations_free"
    image_bytes: Optional[bytes] = None
    is_fallback = False

    # Gemini is opt-in: configuring a key alone does not authorize billing.
    if os.environ.get("SHAH_GEMINI_IMAGE_ENABLED") != "1":
        return {"ok": False, "error": "Gemini image generation is disabled. Configure the API key, model and explicit billing opt-in."}
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("SHAH_GEMINI_IMAGE_MODEL", "").strip()
    if not key or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return {"ok": False, "error": "Configure GEMINI_API_KEY and a supported SHAH_GEMINI_IMAGE_MODEL."}
    if aspect_ratio not in ASPECT_RATIOS or not prompt.strip():
        return {"ok": False, "error": "A prompt and supported aspect ratio are required."}
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", workspace_id):
        return {"ok": False, "error": "Invalid workspace identifier."}
    provider_used = "gemini"
    try:
        payload = {"contents": [{"parts": [{"text": enhanced}]}],
                   "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                                        "imageConfig": {"aspectRatio": aspect_ratio}}}
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
            method="POST")
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError("Response too large")
        result = json.loads(raw)
        for candidate in result.get("candidates", []):
            for part in candidate.get("content", {}).get("parts", []):
                inline = part.get("inlineData", {})
                if inline.get("mimeType") in ("image/png", "image/jpeg"):
                    data = base64.b64decode(inline["data"], validate=True)
                    if data.startswith(b"\x89PNG\r\n\x1a\n"):
                        image_bytes, ext = data, "png"
                    elif data.startswith(b"\xff\xd8"):
                        image_bytes, ext = data, "jpg"
                    if image_bytes:
                        break
            if image_bytes:
                break
        if not image_bytes:
            return {"ok": False, "error": "Gemini returned no supported image."}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": f"Gemini request failed (HTTP {exc.code}). Check model access, quota and billing."}
    except (OSError, ValueError, KeyError, TypeError):
        return {"ok": False, "error": "Gemini request failed or returned invalid image data."}
    filename = f"ai_img_{workspace_id}_{uuid.uuid4().hex}.{ext}"
    out_path = os.path.join(MEDIA_OUTPUT_DIR, filename)

    # Write file to disk
    with open(out_path, "wb") as f:
        f.write(image_bytes)

    latency_ms = int((time.time() - t0) * 1000)
    b64_str = base64.b64encode(image_bytes).decode("ascii")
    mime = "image/jpeg" if filename.endswith(".jpg") else "image/png"
    thumb_url = f"data:{mime};base64,{b64_str}"

    asset_id = None
    if save_to_library and store:
        rel_path = os.path.relpath(out_path, project_root()).replace("\\", "/")
        checksum = hashlib.sha256(image_bytes).hexdigest()[:16]
        cur = store.conn.execute(
            "INSERT INTO social_media_assets (workspace_id, filename, file_type, content_type, "
            "duration_seconds, resolution, frame_rate, has_audio, checksum, status, thumb_url) "
            "VALUES (?, ?, 'image', ?, 0, ?, '0', 0, ?, 'ready', ?)",
            (workspace_id, rel_path, mime, f"{width}x{height}", checksum, thumb_url)
        )
        store.conn.commit()
        asset_id = cur.lastrowid

    return {
        "ok": True,
        "filename": filename,
        "output_path": out_path,
        "asset_id": asset_id,
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "style_applied": style_key,
        "original_prompt": prompt,
        "enhanced_prompt": enhanced,
        "provider": provider_used,
        "is_fallback": is_fallback,
        "latency_ms": latency_ms,
        "image_url": thumb_url,
        "download_url": f"/api/media/download/{asset_id}" if asset_id else None
    }


def get_image_generation_styles() -> Dict[str, Any]:
    """Returns available styles and aspect ratios."""
    return {
        "styles": STYLE_PRESETS,
        "aspect_ratios": list(ASPECT_RATIOS.keys()),
        "free_tier": False,
        "zero_paid_billing_enforced": False,
        "provider": "gemini",
        "enabled": os.environ.get("SHAH_GEMINI_IMAGE_ENABLED") == "1"
    }
