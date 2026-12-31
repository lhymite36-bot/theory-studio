from __future__ import annotations
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from .config import (
    APP_NAME, VERSION,
    find_ffmpeg, get_bundled_music, get_bundle_dir,
    get_projects_dir, load_settings, save_settings,
)
from .media_gatherer import CURATED_PD_SOURCES, download_ia_item, import_local_media, search_internet_archive
from .picture_styles import PICTURE_STYLES, render_picture_style
from .script_gen import generate_script, suggest_hot_topics
from .thumbnail_maker import generate_thumbnail
from .tts_engine import VOICES, ensure_kokoro_models, is_kokoro_ready, preview_voice, synthesize_section
from .video_renderer import render_project

app = FastAPI(title=APP_NAME, version=VERSION)

JOBS: dict[str, dict[str, Any]] = {}
STATE: dict[str, Any] = {
    "project_id": "current",
    "script": None,
    "voice_sections": [],
    "media_items": [],
    "picture_inserts": [],
    "music_id": "obsidian_drone",
    "custom_music": None,
    "thumbnail_path": None,
    "export_pkg": None,
}


def _proj_dir() -> Path:
    d = get_projects_dir() / STATE["project_id"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def _start_job(fn) -> str:
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"id": jid, "status": "running", "progress": 0.0, "message": "Starting...", "result": None, "error": None}

    def cb(pct: float, msg: str):
        JOBS[jid]["progress"] = round(float(pct), 1)
        JOBS[jid]["message"] = msg

    def worker():
        try:
            res = fn(cb)
            JOBS[jid]["status"] = "done"
            JOBS[jid]["progress"] = 100.0
            JOBS[jid]["result"] = res
        except Exception as exc:
            JOBS[jid]["status"] = "error"
            JOBS[jid]["error"] = str(exc)

    threading.Thread(target=worker, daemon=True).start()
    return jid


@app.get("/", response_class=HTMLResponse)
def index():
    html_path = get_bundle_dir() / "web" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/status")
def status():
    settings = load_settings()
    return {
        "app": APP_NAME,
        "version": VERSION,
        "ffmpeg": find_ffmpeg(),
        "kokoro_ready": is_kokoro_ready(),
        "has_gemini_key": bool(settings.get("gemini_api_key")),
        "channel_name": settings.get("channel_name", "THEORY STUDIO"),
        "voices": VOICES,
        "music": get_bundled_music(),
        "picture_styles": PICTURE_STYLES,
        "pd_presets": CURATED_PD_SOURCES,
        "state": {
            "has_script": STATE["script"] is not None,
            "voice_ready": bool(STATE["voice_sections"]),
            "media_count": len(STATE["media_items"]),
            "media_items": STATE["media_items"],
            "picture_inserts": STATE["picture_inserts"],
            "thumbnail_path": STATE["thumbnail_path"],
            "export_pkg": STATE["export_pkg"],
        },
    }


class SettingsReq(BaseModel):
    gemini_api_key: Optional[str] = None
    channel_name: Optional[str] = None


@app.post("/api/settings")
def update_settings(req: SettingsReq):
    updates = {}
    if req.gemini_api_key is not None:
        updates["gemini_api_key"] = req.gemini_api_key.strip()
    if req.channel_name is not None:
        updates["channel_name"] = req.channel_name.strip() or "THEORY STUDIO"
    save_settings(updates)
    return {"ok": True}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found")
    return JOBS[job_id]


@app.post("/api/topics/suggest")
def api_suggest_topics():
    key = load_settings().get("gemini_api_key", "")
    return {"topics": suggest_hot_topics(key)}


class ScriptReq(BaseModel):
    topic: str
    target_minutes: float = 3.0


@app.post("/api/script/generate")
def api_generate_script(req: ScriptReq):
    settings = load_settings()
    script = generate_script(
        topic=req.topic,
        api_key=settings.get("gemini_api_key", ""),
        target_minutes=req.target_minutes,
        channel_name=settings.get("channel_name", "THEORY STUDIO"),
    )
    STATE["script"] = script
    STATE["voice_sections"] = []
    return {"script": script}


@app.post("/api/script/save")
def api_save_script(script: dict):
    STATE["script"] = script
    return {"ok": True}


@app.post("/api/voice/download-kokoro")
def api_download_kokoro():
    jid = _start_job(lambda cb: {"ready": True, "paths": [str(p) for p in ensure_kokoro_models(cb)]})
    return {"job_id": jid}


class VoiceReq(BaseModel):
    voice_id: str = "am_onyx"


@app.post("/api/voice/preview")
def api_voice_preview(req: VoiceReq):
    out_wav = _proj_dir() / "audio" / f"preview_{req.voice_id}.wav"
    jid = _start_job(lambda cb: {"url": f"/api/file?path={preview_voice(req.voice_id, out_wav, cb)}"})
    return {"job_id": jid}


@app.post("/api/voice/generate")
def api_voice_generate(req: VoiceReq):
    if not STATE["script"]:
        raise HTTPException(400, "Generate or enter a script first")
    script = STATE["script"]

    def run(cb):
        sections = [("cold_open", script["cold_open"]["narration"])]
        for idx, ch in enumerate(script.get("chapters", [])):
            sections.append((f"ch_{idx+1:02d}", ch["narration"]))
        results = []
        for i, (tag, text) in enumerate(sections):
            base = 100.0 * i / max(1, len(sections))
            span = 100.0 / max(1, len(sections))
            out_wav = _proj_dir() / "audio" / f"{tag}.wav"
            res = synthesize_section(
                text=text,
                voice_id=req.voice_id,
                out_wav=out_wav,
                progress_cb=lambda p, m, b=base, s=span: cb(b + s * (p / 100.0), f"[{tag}] {m}"),
            )
            results.append(res)
        STATE["voice_sections"] = results
        total_dur = sum(r["duration"] for r in results)
        return {"sections": len(results), "total_duration": round(total_dur, 1)}

    return {"job_id": _start_job(run)}


class IASearchReq(BaseModel):
    query: str
    media_type: str = "movies"


@app.post("/api/media/search-ia")
def api_search_ia(req: IASearchReq):
    return {"items": search_internet_archive(req.query, req.media_type)}


class IADownloadReq(BaseModel):
    identifier: str


@app.post("/api/media/download-ia")
def api_download_ia(req: IADownloadReq):
    def run(cb):
        item = download_ia_item(req.identifier, _proj_dir() / "media", progress_cb=cb)
        STATE["media_items"].append(item)
        return item
    return {"job_id": _start_job(run)}


@app.post("/api/media/upload")
async def api_upload_media(file: UploadFile = File(...), is_trailer: bool = Form(False)):
    dest_dir = _proj_dir() / "media"
    dest_dir.mkdir(parents=True, exist_ok=True)
    raw_path = dest_dir / (file.filename or "upload.bin")
    raw_path.write_bytes(await file.read())
    item = import_local_media(raw_path, dest_dir, is_trailer=is_trailer)
    STATE["media_items"].append(item)
    return {"item": item, "media_items": STATE["media_items"]}


class PictureStyleReq(BaseModel):
    style_id: str
    image_path: str
    caption: str = ""
    second_image_path: Optional[str] = None
    right_caption: str = ""
    section_index: int = 1
    arrow_x: float = 0.45
    arrow_y: float = 0.45


@app.post("/api/picture-styles/preview")
def api_ps_preview(req: PictureStyleReq):
    out_png = _proj_dir() / "previews" / f"ps_{uuid.uuid4().hex[:8]}.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img = render_picture_style(
        style_id=req.style_id,
        image_path=Path(req.image_path),
        caption=req.caption,
        second_image_path=Path(req.second_image_path) if req.second_image_path else None,
        right_caption=req.right_caption,
        arrow_x=req.arrow_x,
        arrow_y=req.arrow_y,
    )
    img.save(str(out_png))
    return {"url": f"/api/file?path={out_png}", "path": str(out_png)}


@app.post("/api/picture-styles/add")
def api_ps_add(req: PictureStyleReq):
    entry = req.model_dump()
    STATE["picture_inserts"].append(entry)
    return {"picture_inserts": STATE["picture_inserts"]}


class ThumbReq(BaseModel):
    top_italic: str = "won't"
    bottom_bold: str = "KNEEL."
    hero_image_path: Optional[str] = None
    show_arrow: bool = True


@app.post("/api/thumbnail/generate")
def api_thumb(req: ThumbReq):
    out_path = _proj_dir() / "export" / "thumbnail_1280x720.png"
    generate_thumbnail(
        out_path=out_path,
        top_italic=req.top_italic,
        bottom_bold=req.bottom_bold,
        hero_image_path=Path(req.hero_image_path) if req.hero_image_path else None,
        show_arrow=req.show_arrow,
    )
    STATE["thumbnail_path"] = str(out_path)
    return {"url": f"/api/file?path={out_path}&t={int(time.time())}", "path": str(out_path)}


class RenderReq(BaseModel):
    music_id: str = "obsidian_drone"
    burn_captions: bool = False


@app.post("/api/render/start")
def api_render(req: RenderReq):
    if not STATE["script"] or not STATE["voice_sections"]:
        raise HTTPException(400, "Generate script and voiceover first")
    music_list = get_bundled_music()
    m_meta = next((m for m in music_list if m["id"] == req.music_id), None)
    music_path = Path(m_meta["file"]) if m_meta else None
    music_credit = m_meta["credit"] if m_meta else ""

    def run(cb):
        pkg = render_project(
            project_dir=_proj_dir(),
            script=STATE["script"],
            voice_sections=STATE["voice_sections"],
            media_items=STATE["media_items"],
            picture_inserts=STATE["picture_inserts"],
            music_path=music_path,
            music_credit=music_credit,
            burn_captions=req.burn_captions,
            progress_cb=cb,
        )
        STATE["export_pkg"] = pkg
        return pkg

    return {"job_id": _start_job(run)}


@app.get("/api/file")
def serve_file(path: str):
    p = Path(path)
    if not p.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(str(p))
