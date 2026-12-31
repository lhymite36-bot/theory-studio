# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [
    ("../theory_studio/assets", "theory_studio/assets"),
    ("../theory_studio/web", "theory_studio/web"),
]
binaries = []
hiddenimports = [
    "theory_studio",
    "theory_studio.__main__",
    "theory_studio.server",
    "theory_studio.config",
    "theory_studio.script_gen",
    "theory_studio.tts_engine",
    "theory_studio.media_gatherer",
    "theory_studio.picture_styles",
    "theory_studio.thumbnail_maker",
    "theory_studio.video_renderer",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "kokoro_onnx",
    "onnxruntime",
    "soundfile",
    "webview",
    "multipart",
]

for pkg in ("kokoro_onnx", "espeakng_loader", "phonemizer", "language_tags"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

a = Analysis(
    ["launcher.py"],
    pathex=[".."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["torch", "tensorflow", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TheoryStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="TheoryStudioApp",
)
