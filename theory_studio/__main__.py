from __future__ import annotations
import argparse
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from .config import APP_NAME, VERSION, find_ffmpeg, get_bundled_music, get_font_path
from .script_gen import generate_script
from .picture_styles import PICTURE_STYLES, render_chapter_card, render_end_screen
from .thumbnail_maker import generate_thumbnail


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_selftest() -> int:
    print(f"{APP_NAME} v{VERSION} self-test...")
    print("FFmpeg:", find_ffmpeg())
    print("Fonts:", [str(get_font_path(k)) for k in ("condensed", "serif", "serif_italic", "sans")])
    print("Music tracks:", len(get_bundled_music()))
    print("Picture styles:", len(PICTURE_STYLES))
    sc = generate_script("Why Superman's First Enemies Were Machines, Not Men", target_minutes=1.5)
    assert "cold_open" in sc and len(sc["chapters"]) >= 2
    img = render_chapter_card("01", "THE SCAR")
    assert img.size == (1920, 1080)
    end = render_end_screen("THEORY STUDIO")
    assert end.size == (1920, 1080)
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as td:
        th = generate_thumbnail(Path(td) / "thumb.png", "won't", "KNEEL.")
        assert th.exists() and th.stat().st_size > 5000
    print("SELFTEST PASSED")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--selftest", action="store_true", help="Run non-interactive self-test")
    parser.add_argument("--server", action="store_true", help="Run web server without GUI window")
    parser.add_argument("--port", type=int, default=0, help="Port to bind")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(run_selftest())

    port = args.port or _free_port()
    url = f"http://127.0.0.1:{port}"

    from .server import app

    if args.server:
        print(f"Theory Studio server running at {url}")
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        return

    t = threading.Thread(
        target=lambda: uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning"),
        daemon=True,
    )
    t.start()
    time.sleep(0.8)

    try:
        import webview
        webview.create_window(
            f"{APP_NAME} — Movie & Comics Theory Video Maker",
            url,
            width=1340,
            height=860,
            min_size=(1080, 700),
            background_color="#0A0B0F",
        )
        webview.start()
    except Exception:
        webbrowser.open(url)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
