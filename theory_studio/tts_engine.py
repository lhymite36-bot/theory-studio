from __future__ import annotations
import os
import re
import subprocess
import sys
import wave
from pathlib import Path
from typing import Callable, Optional
import numpy as np
import requests
import soundfile as sf

from .config import get_models_dir, find_ffmpeg

KOKORO_MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx"
KOKORO_VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

VOICES = [
    {"id": "am_onyx", "name": "Onyx — Deep American Baritone (Default)", "engine": "kokoro", "lang": "en-us", "style": "Deep, dark, authoritative"},
    {"id": "am_michael", "name": "Michael — Warm Cinematic Narrator", "engine": "kokoro", "lang": "en-us", "style": "Smooth, documentary warmth"},
    {"id": "bm_george", "name": "George — British Authority", "engine": "kokoro", "lang": "en-gb", "style": "Crisp British essayist"},
    {"id": "bm_lewis", "name": "Lewis — Dark British Storyteller", "engine": "kokoro", "lang": "en-gb", "style": "Brooding, measured"},
    {"id": "am_adam", "name": "Adam — Classic Deep Male", "engine": "kokoro", "lang": "en-us", "style": "Clear, punchy baritone"},
    {"id": "af_heart", "name": "Heart — Warm Female Narrator", "engine": "kokoro", "lang": "en-us", "style": "Expressive female essayist"},
    {"id": "chatterbox_default", "name": "Chatterbox Studio — Expressive Narrator (MIT, Slower)", "engine": "chatterbox", "lang": "en-us", "style": "Ultra-realistic studio voice (CPU slower)"},
    {"id": "en-US-ChristopherNeural", "name": "Christopher (Edge Fallback)", "engine": "edge", "lang": "en-us", "style": "Online fallback"},
    {"id": "en-GB-RyanNeural", "name": "Ryan (Edge Fallback)", "engine": "edge", "lang": "en-gb", "style": "Online British fallback"},
]

_kokoro_instance = None


def kokoro_paths() -> tuple[Path, Path]:
    d = get_models_dir() / "kokoro"
    d.mkdir(parents=True, exist_ok=True)
    return d / "kokoro-v1.0.int8.onnx", d / "voices-v1.0.bin"


def is_kokoro_ready() -> bool:
    m, v = kokoro_paths()
    return m.exists() and m.stat().st_size > 50_000_000 and v.exists() and v.stat().st_size > 10_000_000


def _download_with_progress(url: str, dest: Path, cb: Optional[Callable[[float, str], None]], base_pct: float, span_pct: float, label: str) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
                    done += len(chunk)
                    if cb and total > 0:
                        pct = base_pct + span_pct * (done / total)
                        cb(pct, f"Downloading {label}: {done/1048576:.1f} / {total/1048576:.1f} MB")
    tmp.replace(dest)


def ensure_kokoro_models(progress_cb: Optional[Callable[[float, str], None]] = None) -> tuple[Path, Path]:
    model_path, voices_path = kokoro_paths()
    if not (model_path.exists() and model_path.stat().st_size > 50_000_000):
        _download_with_progress(KOKORO_MODEL_URL, model_path, progress_cb, 0.0, 75.0, "Kokoro-82M model (88 MB)")
    if not (voices_path.exists() and voices_path.stat().st_size > 10_000_000):
        _download_with_progress(KOKORO_VOICES_URL, voices_path, progress_cb, 75.0, 25.0, "Kokoro voices (27 MB)")
    if progress_cb:
        progress_cb(100.0, "Kokoro-82M ready (100% offline)")
    return model_path, voices_path


def _get_kokoro(progress_cb: Optional[Callable[[float, str], None]] = None):
    global _kokoro_instance
    if _kokoro_instance is None:
        from kokoro_onnx import Kokoro
        model_path, voices_path = ensure_kokoro_models(progress_cb)
        _kokoro_instance = Kokoro(str(model_path), str(voices_path))
    return _kokoro_instance


def _split_sentences(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?])\s+", clean)
    return [p.strip() for p in parts if p.strip()]


def _estimate_word_timings(sentence: str, start_sec: float, duration_sec: float) -> list[dict]:
    words = [w for w in sentence.split() if w]
    if not words:
        return []
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", w))) for w in words]
    total_w = sum(weights) or 1
    out = []
    cursor = start_sec
    for w, wt in zip(words, weights):
        dur = duration_sec * (wt / total_w)
        out.append({"word": w, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
        cursor += dur
    return out


def _synthesize_kokoro_sentence(kokoro, text: str, voice_id: str, lang: str) -> tuple[np.ndarray, int]:
    # Strictly 1.0x speed — Pedro's rule: never speed up voice or video
    samples, sr = kokoro.create(text, voice=voice_id, speed=1.0, lang=lang)
    return np.asarray(samples, dtype=np.float32), int(sr)


def _synthesize_chatterbox_sentence(text: str, progress_cb: Optional[Callable[[float, str], None]] = None) -> tuple[np.ndarray, int]:
    try:
        from chatterbox.tts import ChatterboxTTS
    except ImportError as exc:
        raise RuntimeError(
            "Chatterbox (MIT) is not installed yet. Click 'Install Chatterbox Studio' in Voice settings or use Kokoro-82M (default)."
        ) from exc
    if progress_cb:
        progress_cb(20.0, "Loading Chatterbox Studio (MIT) on CPU...")
    model = ChatterboxTTS.from_pretrained(device="cpu")
    wav = model.generate(text)
    samples = wav.squeeze().cpu().numpy().astype(np.float32)
    return samples, int(model.sr)


def _synthesize_edge_sentence(text: str, voice_id: str, tmp_dir: Path, idx: int) -> tuple[np.ndarray, int]:
    import asyncio
    import edge_tts
    mp3_path = tmp_dir / f"edge_{idx}.mp3"
    wav_path = tmp_dir / f"edge_{idx}.wav"

    async def _run():
        comm = edge_tts.Communicate(text, voice_id, rate="+0%")
        await comm.save(str(mp3_path))

    asyncio.run(_run())
    subprocess.run(
        [find_ffmpeg(), "-y", "-i", str(mp3_path), "-ar", "24000", "-ac", "1", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    data, sr = sf.read(str(wav_path), dtype="float32")
    return np.asarray(data, dtype=np.float32), int(sr)


def apply_baritone_eq_and_loudnorm(in_wav: Path, out_wav: Path) -> None:
    """Apply The Twisted Takes warm baritone EQ & EBU R128 -16 LUFS normalization."""
    af = (
        "highpass=f=70,"
        "equalizer=f=160:t=q:w=1.2:g=2.5,"
        "equalizer=f=380:t=q:w=1.5:g=-1.5,"
        "equalizer=f=3200:t=q:w=1.4:g=1.5,"
        "acompressor=threshold=-20dB:ratio=3:attack=15:release=120:makeup=2,"
        "loudnorm=I=-16:TP=-2:LRA=4"
    )
    subprocess.run(
        [find_ffmpeg(), "-y", "-i", str(in_wav), "-af", af, "-ar", "44100", "-ac", "1", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def preview_voice(voice_id: str, out_wav: Path, progress_cb: Optional[Callable[[float, str], None]] = None) -> Path:
    sample_text = "Look closely at the story, and you'll notice something that doesn't make sense."
    vmeta = next((v for v in VOICES if v["id"] == voice_id), VOICES[0])
    engine = vmeta["engine"]
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_suffix(".raw.wav")

    if engine == "kokoro":
        kokoro = _get_kokoro(progress_cb)
        samples, sr = _synthesize_kokoro_sentence(kokoro, sample_text, voice_id, vmeta["lang"])
    elif engine == "chatterbox":
        samples, sr = _synthesize_chatterbox_sentence(sample_text, progress_cb)
    else:
        samples, sr = _synthesize_edge_sentence(sample_text, voice_id, out_wav.parent, 0)

    sf.write(str(raw_wav), samples, sr)
    apply_baritone_eq_and_loudnorm(raw_wav, out_wav)
    if raw_wav.exists():
        raw_wav.unlink()
    return out_wav


def synthesize_section(
    text: str,
    voice_id: str,
    out_wav: Path,
    progress_cb: Optional[Callable[[float, str], None]] = None,
) -> dict:
    """Synthesize a narration section at 1.0x speed, returning duration and word timestamps."""
    vmeta = next((v for v in VOICES if v["id"] == voice_id), VOICES[0])
    engine = vmeta["engine"]
    sentences = _split_sentences(text)
    if not sentences:
        raise ValueError("Empty narration text")

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    raw_wav = out_wav.with_suffix(".raw.wav")
    kokoro = _get_kokoro(progress_cb) if engine == "kokoro" else None

    chunks: list[np.ndarray] = []
    word_timings: list[dict] = []
    sr_final = 24000
    cursor = 0.0
    pause_sec = 0.28  # Matches STYLE-SPEC measured 0.25-0.35s sentence pause

    for idx, sent in enumerate(sentences):
        if progress_cb:
            progress_cb(10.0 + 80.0 * (idx / max(1, len(sentences))), f"Synthesizing sentence {idx+1}/{len(sentences)}...")
        if engine == "kokoro":
            samples, sr = _synthesize_kokoro_sentence(kokoro, sent, voice_id, vmeta["lang"])
        elif engine == "chatterbox":
            samples, sr = _synthesize_chatterbox_sentence(sent, progress_cb)
        else:
            samples, sr = _synthesize_edge_sentence(sent, voice_id, out_wav.parent, idx)

        sr_final = sr
        sent_dur = len(samples) / float(sr)
        word_timings.extend(_estimate_word_timings(sent, cursor, sent_dur))
        chunks.append(samples)
        cursor += sent_dur
        if idx < len(sentences) - 1:
            chunks.append(np.zeros(int(sr * pause_sec), dtype=np.float32))
            cursor += pause_sec

    full_audio = np.concatenate(chunks)
    sf.write(str(raw_wav), full_audio, sr_final)
    apply_baritone_eq_and_loudnorm(raw_wav, out_wav)
    if raw_wav.exists():
        raw_wav.unlink()

    if progress_cb:
        progress_cb(100.0, "Voiceover ready")
    return {
        "wav": str(out_wav),
        "duration": round(cursor, 3),
        "words": word_timings,
        "engine": engine,
        "voice_id": voice_id,
    }
