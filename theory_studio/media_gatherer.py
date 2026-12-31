from __future__ import annotations
import re
import shutil
import requests
from pathlib import Path
from typing import Callable, Optional

CURATED_PD_SOURCES = {
    "fleischer_superman": {
        "label": "1940s Fleischer Superman Cartoons (Public Domain)",
        "query": "creator:(Fleischer) AND title:(Superman) AND mediatype:(movies)",
        "credit": "Max Fleischer's Superman (1941–1942), Public Domain via Internet Archive",
    },
    "classic_scifi_noir": {
        "label": "Public Domain Sci-Fi & Noir Films (Metropolis, Night of the Living Dead, Nosferatu)",
        "query": "(title:(Metropolis) OR title:(Night of the Living Dead) OR title:(Nosferatu)) AND mediatype:(movies)",
        "credit": "Public Domain Classic Cinema via Internet Archive",
    },
    "golden_age_comics": {
        "label": "Golden Age Public Domain Comics (Digital Comic Museum / Comic Book Plus)",
        "query": "(collection:(comics_inbox) OR collection:(digitalcomicmuseum) OR subject:(golden age comics)) AND mediatype:(texts)",
        "credit": "Golden Age Public Domain Comics via Internet Archive / Digital Comic Museum",
    },
}


def search_internet_archive(query: str, media_type: str = "movies", rows: int = 8) -> list[dict]:
    """Search Internet Archive for free public-domain films or Golden Age comics."""
    q = f"({query}) AND mediatype:({media_type})" if "mediatype:" not in query else query
    url = "https://archive.org/advancedsearch.php"
    params = {
        "q": q,
        "fl[]": ["identifier", "title", "year", "creator", "mediatype", "downloads"],
        "sort[]": "downloads desc",
        "rows": rows,
        "page": 1,
        "output": "json",
    }
    r = requests.get(url, params=params, timeout=20)
    r.raise_for_status()
    docs = r.json().get("response", {}).get("docs", [])
    results = []
    for d in docs:
        ident = d.get("identifier", "")
        if not ident:
            continue
        results.append({
            "identifier": ident,
            "title": d.get("title", ident),
            "year": d.get("year", ""),
            "creator": d.get("creator", "Public Domain"),
            "mediatype": d.get("mediatype", media_type),
            "thumb": f"https://archive.org/services/img/{ident}",
            "url": f"https://archive.org/details/{ident}",
        })
    return results


def download_ia_item(
    identifier: str,
    dest_dir: Path,
    max_mb: float = 80.0,
    progress_cb: Optional[Callable[[float, str], None]] = None,
) -> dict:
    """Download the best lightweight MP4 or comic cover/page JPEG from an Internet Archive item."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    meta = requests.get(f"https://archive.org/metadata/{identifier}", timeout=20).json()
    files = meta.get("files", [])
    title = meta.get("metadata", {}).get("title", identifier)
    mediatype = meta.get("metadata", {}).get("mediatype", "movies")

    chosen = None
    if mediatype == "movies":
        mp4s = [f for f in files if str(f.get("name", "")).lower().endswith(".mp4")]
        mp4s.sort(key=lambda f: int(f.get("size") or 999_999_999))
        for f in mp4s:
            sz_mb = int(f.get("size") or 0) / 1048576.0
            if 1.0 <= sz_mb <= max_mb:
                chosen = f
                break
        if not chosen and mp4s:
            chosen = mp4s[0]
    else:
        imgs = [f for f in files if str(f.get("name", "")).lower().endswith((".jpg", ".jpeg", ".png"))]
        if imgs:
            chosen = imgs[0]

    if not chosen:
        # Fallback: item thumbnail image
        thumb_url = f"https://archive.org/services/img/{identifier}"
        out_path = dest_dir / f"{re.sub(r'[^A-Za-z0-9_-]', '_', identifier)}.jpg"
        r = requests.get(thumb_url, timeout=20)
        r.raise_for_status()
        out_path.write_bytes(r.content)
        return {
            "path": str(out_path),
            "kind": "image",
            "title": title,
            "is_trailer": False,
            "credit": f"{title} — Public Domain via Internet Archive ({identifier})",
        }

    fname = chosen["name"]
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(fname).name)
    out_path = dest_dir / f"{identifier}_{safe_name}"
    dl_url = f"https://archive.org/download/{identifier}/{fname}"

    if not out_path.exists():
        tmp = out_path.with_suffix(out_path.suffix + ".part")
        with requests.get(dl_url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or chosen.get("size") or 0)
            done = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
                        done += len(chunk)
                        if progress_cb and total > 0:
                            progress_cb(min(99.0, 100.0 * done / total), f"Downloading {title}: {done/1048576:.1f} MB")
        tmp.replace(out_path)

    kind = "video" if out_path.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm") else "image"
    if progress_cb:
        progress_cb(100.0, f"Downloaded {title}")
    return {
        "path": str(out_path),
        "kind": kind,
        "title": title,
        "is_trailer": False,
        "credit": f"{title} — Public Domain via Internet Archive ({identifier})",
    }


def import_local_media(src_path: Path, dest_dir: Path, is_trailer: bool = False) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", src_path.name)
    out_path = dest_dir / safe
    if src_path.resolve() != out_path.resolve():
        shutil.copy2(src_path, out_path)
    kind = "video" if out_path.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm", ".avi") else "image"
    return {
        "path": str(out_path),
        "kind": kind,
        "title": src_path.stem,
        "is_trailer": is_trailer,
        "credit": f"Commentary clip: {src_path.stem}" if is_trailer else f"Local asset: {src_path.stem}",
    }
