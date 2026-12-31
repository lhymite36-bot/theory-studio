from __future__ import annotations
import json
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "Theory Studio"
VERSION = "1.0.0"


def get_bundle_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "theory_studio"
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / "TheoryStudio"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_projects_dir() -> Path:
    d = get_data_dir() / "projects"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_models_dir() -> Path:
    d = get_data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_settings_path() -> Path:
    return get_data_dir() / "settings.json"


def load_settings() -> dict:
    p = get_settings_path()
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    if not data.get("gemini_api_key"):
        data["gemini_api_key"] = os.environ.get("GEMINI_API_KEY", "")
    return data


def save_settings(updates: dict) -> dict:
    cur = load_settings()
    cur.update(updates)
    get_settings_path().write_text(json.dumps(cur, indent=2), encoding="utf-8")
    return cur


def get_font_path(name: str) -> Path:
    fonts_dir = get_bundle_dir() / "assets" / "fonts"
    mapping = {
        "condensed": "Anton-Regular.ttf",
        "serif": "PlayfairDisplaySC-Bold.ttf",
        "serif_italic": "InriaSerif-BoldItalic.ttf",
        "sans": "DejaVuSans-Bold.ttf",
    }
    p = fonts_dir / mapping.get(name, name)
    if p.exists():
        return p
    # System fallbacks
    for candidate in [
        Path("C:/Windows/Fonts/impact.ttf"),
        Path("C:/Windows/Fonts/georgia.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]:
        if candidate.exists():
            return candidate
    return p


def get_bundled_music() -> list[dict]:
    music_dir = get_bundle_dir() / "assets" / "music"
    tracks = [
        {
            "id": "obsidian_drone",
            "title": "Obsidian Drone (Dark Ambient)",
            "file": str(music_dir / "obsidian_drone.mp3"),
            "license": "CC0 Public Domain",
            "credit": "Obsidian Drone — Theory Studio Built-in (CC0 Public Domain)",
            "mood": "Deep ominous sub-bass drone",
        },
        {
            "id": "battleworld_tension",
            "title": "Battleworld Tension (Suspense Pad)",
            "file": str(music_dir / "battleworld_tension.mp3"),
            "license": "CC0 Public Domain",
            "credit": "Battleworld Tension — Theory Studio Built-in (CC0 Public Domain)",
            "mood": "Slow dark cinematic suspense",
        },
        {
            "id": "darkling",
            "title": "Darkling (Kevin MacLeod)",
            "file": str(music_dir / "darkling.mp3"),
            "license": "CC-BY 4.0",
            "credit": "Darkling by Kevin MacLeod (incompetech.com) — Licensed under Creative Commons: By Attribution 4.0 License",
            "mood": "Brooding mystery underscore",
        },
    ]
    return [t for t in tracks if Path(t["file"]).exists()]


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    if os.name == "nt":
        # Check common WinGet / local locations
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        for p in local.glob("Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe"):
            return str(p)
        bundled = get_bundle_dir().parent / "ffmpeg.exe"
        if bundled.exists():
            return str(bundled)
    return "ffmpeg"


def find_ffprobe() -> str:
    found = shutil.which("ffprobe")
    if found:
        return found
    ff = Path(find_ffmpeg())
    cand = ff.parent / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if cand.exists():
        return str(cand)
    return "ffprobe"
