from __future__ import annotations
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Callable, Optional
from PIL import Image

from .config import find_ffmpeg, find_ffprobe
from .picture_styles import (
    W, H,
    _dark_cinematic_bg,
    _add_gold_particles,
    render_chapter_card,
    render_end_screen,
    render_keyword_overlay,
    render_left_callout_overlay,
    render_picture_style,
)


def _probe_duration(path: Path) -> float:
    cmd = [
        find_ffprobe(), "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def _fmt_ts(sec: float) -> str:
    s = max(0, int(round(sec)))
    m, r = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{r:02d}" if h else f"{m}:{r:02d}"


def _find_trigger_time(words: list[dict], trigger_phrase: str, fallback_sec: float) -> float:
    tokens = [re.sub(r"[^a-z0-9]", "", t.lower()) for t in trigger_phrase.split() if t.strip()]
    tokens = [t for t in tokens if t]
    if not tokens or not words:
        return fallback_sec
    norm_words = [re.sub(r"[^a-z0-9]", "", str(w["word"]).lower()) for w in words]
    for i in range(len(norm_words) - len(tokens) + 1):
        if norm_words[i : i + len(tokens)] == tokens:
            return float(words[i]["start"])
    # Partial match on first significant token
    key = max(tokens, key=len)
    for i, nw in enumerate(norm_words):
        if key and key in nw:
            return float(words[i]["start"])
    return fallback_sec


def _make_image_clip(img_path: Path, out_mp4: Path, duration: float, zoom_dir: str = "in", grade: bool = False) -> None:
    """Turn a 1920x1080 still into a smooth 30fps Ken Burns clip (CPU-friendly)."""
    frames = max(15, int(round(duration * 30)))
    if zoom_dir == "in":
        z_expr = f"1+0.07*on/{frames}"
    else:
        z_expr = f"1.07-0.07*on/{frames}"
    vf_parts = [
        f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1920x1080:fps=30",
    ]
    if grade:
        vf_parts.append("eq=contrast=1.10:brightness=-0.05:saturation=0.76,vignette=PI/4,noise=alls=4:allf=t+u")
    vf_parts.append(f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.1, duration-0.25):.2f}:d=0.25")
    cmd = [
        find_ffmpeg(), "-y",
        "-loop", "1", "-i", str(img_path),
        "-t", f"{duration:.3f}",
        "-vf", ",".join(vf_parts),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-an", str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _make_video_subclip(src_mp4: Path, out_mp4: Path, start_sec: float, duration: float) -> None:
    """Extract a 1.0x-speed subclip, graded in The Twisted Takes dark teal/gold aesthetic."""
    vf = (
        "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
        "fps=30,"
        "eq=contrast=1.12:brightness=-0.06:saturation=0.74,"
        "colorbalance=rs=-0.04:gs=0.01:bs=0.04:rh=0.05:gh=0.02:bh=-0.03,"
        "vignette=PI/4,"
        "noise=alls=5:allf=t+u,"
        f"fade=t=in:st=0:d=0.2,fade=t=out:st={max(0.1, duration-0.2):.2f}:d=0.2"
    )
    cmd = [
        find_ffmpeg(), "-y",
        "-ss", f"{max(0.0, start_sec):.2f}",
        "-i", str(src_mp4),
        "-t", f"{duration:.3f}",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-an", str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _make_dark_motion_graphic(work_dir: Path, idx: int, duration: float) -> Path:
    img_path = work_dir / f"mg_{idx}.png"
    bg = _dark_cinematic_bg(None)
    bg = _add_gold_particles(bg, seed=100 + idx, count=60)
    bg.convert("RGB").save(str(img_path))
    out_mp4 = work_dir / f"mg_{idx}.mp4"
    _make_image_clip(img_path, out_mp4, duration, zoom_dir="in" if idx % 2 == 0 else "out", grade=False)
    return out_mp4


def _write_srt(all_words: list[dict], srt_path: Path) -> None:
    """Group word timestamps into clean 4-6 word subtitle lines for optional burned-in captions."""
    lines = []
    idx = 1
    chunk = []
    for w in all_words:
        chunk.append(w)
        if len(chunk) >= 5 or str(w["word"]).endswith((".", "!", "?")):
            st = chunk[0]["start"]
            en = max(st + 0.3, chunk[-1]["end"])
            txt = " ".join(c["word"] for c in chunk)
            lines.append((idx, st, en, txt))
            idx += 1
            chunk = []
    if chunk:
        lines.append((idx, chunk[0]["start"], chunk[-1]["end"], " ".join(c["word"] for c in chunk)))

    def fmt(t: float) -> str:
        ms = int(round((t - int(t)) * 1000))
        s = int(t) % 60
        m = (int(t) // 60) % 60
        h = int(t) // 3600
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    with open(srt_path, "w", encoding="utf-8") as f:
        for i, st, en, txt in lines:
            f.write(f"{i}\n{fmt(st)} --> {fmt(en)}\n{txt}\n\n")


def render_project(
    project_dir: Path,
    script: dict,
    voice_sections: list[dict],
    media_items: list[dict],
    picture_inserts: list[dict],
    music_path: Optional[Path] = None,
    music_credit: str = "",
    burn_captions: bool = False,
    progress_cb: Optional[Callable[[float, str], None]] = None,
) -> dict:
    """Render complete 1080p 30fps 1.0x Twisted Takes video essay + YouTube export package."""
    work_dir = project_dir / "render_work"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir = project_dir / "export"
    out_dir.mkdir(parents=True, exist_ok=True)

    video_pool = [m for m in media_items if m.get("kind") == "video" and Path(m["path"]).exists()]
    image_pool = [m for m in media_items if m.get("kind") == "image" and Path(m["path"]).exists()]
    video_durations = {}
    for vm in video_pool:
        try:
            video_durations[vm["path"]] = _probe_duration(Path(vm["path"]))
        except Exception:
            video_durations[vm["path"]] = 20.0

    if progress_cb:
        progress_cb(5.0, "Planning timeline & chapter timestamps...")

    # Build master narration timeline + chapter timestamps + overlay events
    chapter_timestamps: list[tuple[float, str]] = []
    video_segments: list[Path] = []
    audio_parts: list[tuple[str, float, Optional[Path]]] = []  # ("voice"|"silence", dur, wav_path)
    overlays: list[dict] = []  # {png, start, end}
    all_words_global: list[dict] = []

    cursor = 0.0
    vid_cursor_map: dict[str, float] = {vm["path"]: 4.0 for vm in video_pool}
    seg_idx = 0
    img_idx = 0
    vid_idx = 0

    # Map user-placed picture inserts by section index
    inserts_by_section: dict[int, list[dict]] = {}
    for ins in picture_inserts:
        sec_i = int(ins.get("section_index", 1))
        inserts_by_section.setdefault(sec_i, []).append(ins)

    total_sections = len(voice_sections)
    for s_idx, vsec in enumerate(voice_sections):
        if progress_cb:
            progress_cb(10.0 + 45.0 * (s_idx / max(1, total_sections)), f"Building visuals for section {s_idx+1}/{total_sections}...")

        is_cold = (s_idx == 0)
        sec_meta = script["cold_open"] if is_cold else script["chapters"][s_idx - 1]
        sec_dur = float(vsec["duration"])

        if is_cold:
            chapter_timestamps.append((0.0, script.get("title", "Intro")))
        else:
            # 0.6s dramatic breath + 2.6s chapter card
            ch_num = str(sec_meta.get("number", f"{s_idx:02d}"))
            ch_title = str(sec_meta.get("title", f"Chapter {s_idx}"))
            chapter_timestamps.append((cursor, f"Chapter {ch_num}: {ch_title}"))

            card_dur = 2.6
            bg_img = Path(image_pool[img_idx % len(image_pool)]["path"]) if image_pool else None
            card_png = work_dir / f"chapter_{ch_num}.png"
            render_chapter_card(ch_num, ch_title, bg_img).save(str(card_png))
            card_mp4 = work_dir / f"seg_{seg_idx:03d}_ch.mp4"
            _make_image_clip(card_png, card_mp4, card_dur, zoom_dir="in", grade=False)
            video_segments.append(card_mp4)
            audio_parts.append(("silence", card_dur, None))
            cursor += card_dur
            seg_idx += 1

        sec_start_time = cursor
        audio_parts.append(("voice", sec_dur, Path(vsec["wav"])))
        for w in vsec.get("words", []):
            all_words_global.append({
                "word": w["word"],
                "start": round(sec_start_time + float(w["start"]), 3),
                "end": round(sec_start_time + float(w["end"]), 3),
            })

        # Schedule kinetic key-word pop-ups for this section
        popups = sec_meta.get("popups", []) or []
        for p_i, pop in enumerate(popups):
            trig = str(pop.get("trigger_phrase", ""))
            disp = str(pop.get("display_text", "")).strip()
            if not disp:
                continue
            fallback = sec_dur * ((p_i + 1) / (len(popups) + 1))
            rel_t = _find_trigger_time(vsec.get("words", []), trig, fallback)
            abs_t = sec_start_time + rel_t
            ov_png = work_dir / f"ov_kw_{s_idx}_{p_i}.png"
            render_keyword_overlay(disp, str(pop.get("color", "gold"))).save(str(ov_png))
            overlays.append({"png": ov_png, "start": abs_t, "end": min(sec_start_time + sec_dur, abs_t + 1.8)})

        # Schedule left-aligned highlight callout card once per section (around 60% through)
        callout = sec_meta.get("callout")
        if callout and callout.get("highlight"):
            c_png = work_dir / f"ov_call_{s_idx}.png"
            render_left_callout_overlay(
                str(callout.get("eyebrow", "")),
                str(callout.get("line1", "")),
                str(callout.get("highlight", "")),
                str(callout.get("color", "gold")),
            ).save(str(c_png))
            c_start = sec_start_time + sec_dur * 0.52
            overlays.append({"png": c_png, "start": c_start, "end": min(sec_start_time + sec_dur - 0.3, c_start + 2.8)})

        # Fill section video duration with 4.0-5.0s cuts, auto-mixing video clips, Picture Style inserts, and dark motion graphics
        remaining = sec_dur
        sec_inserts = list(inserts_by_section.get(s_idx, []))
        # Auto-insert a Picture Style card if we have comic/still images and user didn't place one for this chapter
        if not sec_inserts and image_pool and not is_cold:
            cue = sec_meta.get("picture_cue") or {}
            img_item = image_pool[img_idx % len(image_pool)]
            img_idx += 1
            sec_inserts.append({
                "style_id": cue.get("style", "framed_crimson" if s_idx % 2 == 1 else "framed_gold"),
                "image_path": img_item["path"],
                "caption": cue.get("caption", sec_meta.get("title", "")),
            })

        shot_num = 0
        while remaining > 0.15:
            shot_dur = min(remaining, 3.6 if is_cold else 4.5)
            if remaining - shot_dur < 1.2:
                shot_dur = remaining

            # Place a Picture Style insert on shot #1 of the section if available
            if sec_inserts and shot_num == 1:
                ins = sec_inserts.pop(0)
                ps_png = work_dir / f"ps_{seg_idx:03d}.png"
                render_picture_style(
                    style_id=ins.get("style_id", "framed_crimson"),
                    image_path=Path(ins["image_path"]),
                    caption=str(ins.get("caption", "")),
                    second_image_path=Path(ins["second_image_path"]) if ins.get("second_image_path") else None,
                    right_caption=str(ins.get("right_caption", "")),
                    arrow_x=float(ins.get("arrow_x", 0.45)),
                    arrow_y=float(ins.get("arrow_y", 0.45)),
                ).save(str(ps_png))
                ps_mp4 = work_dir / f"seg_{seg_idx:03d}_ps.mp4"
                _make_image_clip(ps_png, ps_mp4, shot_dur, zoom_dir="in", grade=False)
                video_segments.append(ps_mp4)
            elif video_pool and (shot_num % 3 != 2 or not image_pool):
                vm = video_pool[vid_idx % len(video_pool)]
                vid_idx += 1
                vpath = vm["path"]
                vdur = video_durations.get(vpath, 20.0)
                # Keep trailer clips strictly <= 4.0s per cut
                if vm.get("is_trailer"):
                    shot_dur = min(shot_dur, 4.0)
                st = vid_cursor_map.get(vpath, 4.0)
                if st + shot_dur >= vdur - 2.0:
                    st = 3.0
                vid_cursor_map[vpath] = st + shot_dur + 3.0
                sub_mp4 = work_dir / f"seg_{seg_idx:03d}_vid.mp4"
                _make_video_subclip(Path(vpath), sub_mp4, st, shot_dur)
                video_segments.append(sub_mp4)
            elif image_pool:
                im = image_pool[img_idx % len(image_pool)]
                img_idx += 1
                kb_png = work_dir / f"kb_{seg_idx:03d}.png"
                render_picture_style("ken_burns", Path(im["path"])).save(str(kb_png))
                kb_mp4 = work_dir / f"seg_{seg_idx:03d}_kb.mp4"
                _make_image_clip(kb_png, kb_mp4, shot_dur, zoom_dir="in" if shot_num % 2 == 0 else "out", grade=False)
                video_segments.append(kb_mp4)
            else:
                mg_mp4 = _make_dark_motion_graphic(work_dir, seg_idx, shot_dur)
                video_segments.append(mg_mp4)

            remaining -= shot_dur
            seg_idx += 1
            shot_num += 1

        cursor += sec_dur

    # End Screen Card (4.5s)
    end_dur = 4.5
    end_png = work_dir / "end_screen.png"
    render_end_screen(script.get("channel_name", "THEORY STUDIO")).save(str(end_png))
    end_mp4 = work_dir / f"seg_{seg_idx:03d}_end.mp4"
    _make_image_clip(end_png, end_mp4, end_dur, zoom_dir="in", grade=False)
    video_segments.append(end_mp4)
    audio_parts.append(("silence", end_dur, None))
    total_dur = cursor + end_dur

    if progress_cb:
        progress_cb(60.0, "Assembling 1080p video timeline...")

    # Concatenate all base video segments
    concat_txt = work_dir / "concat.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for vp in video_segments:
            safe_p = str(vp.resolve()).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{safe_p}'\n")

    base_video = work_dir / "base_video.mp4"
    subprocess.run(
        [find_ffmpeg(), "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(base_video)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    if progress_cb:
        progress_cb(70.0, "Mastering voiceover + ducked dark ambient music (-16 LUFS)...")

    # Build master voice WAV (with silences during chapter cards & end screen)
    voice_concat_inputs = []
    voice_filter_parts = []
    for i, (kind, dur, wp) in enumerate(audio_parts):
        if kind == "voice" and wp is not None:
            voice_concat_inputs.extend(["-i", str(wp)])
            voice_filter_parts.append(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{i}]")
        else:
            voice_concat_inputs.extend(["-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"])
            voice_filter_parts.append(f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{i}]")

    concat_labels = "".join(f"[a{i}]" for i in range(len(audio_parts)))
    master_voice = work_dir / "master_voice.wav"
    subprocess.run(
        [
            find_ffmpeg(), "-y",
            *voice_concat_inputs,
            "-filter_complex", f"{';'.join(voice_filter_parts)};{concat_labels}concat=n={len(audio_parts)}:v=0:a=1[vout]",
            "-map", "[vout]", str(master_voice),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    master_audio = work_dir / "master_audio.m4a"
    if music_path and Path(music_path).exists():
        # Sidechain ducking: music sits ~-16 dB under voice, swells during chapter cards & outro
        af_mix = (
            "[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
            f"afade=t=in:st=0:d=1.5,afade=t=out:st={max(0.5, total_dur-2.0):.2f}:d=2.0,"
            "volume=-12dB[mus];"
            "[0:a]asplit=2[v_main][v_sc];"
            "[mus][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=90:release=600:makeup=1[mus_duck];"
            "[v_main][mus_duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-16:TP=-2:LRA=4[aout]"
        )
        subprocess.run(
            [
                find_ffmpeg(), "-y",
                "-i", str(master_voice),
                "-stream_loop", "-1", "-i", str(music_path),
                "-t", f"{total_dur:.3f}",
                "-filter_complex", af_mix,
                "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(master_audio),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.run(
            [find_ffmpeg(), "-y", "-i", str(master_voice), "-c:a", "aac", "-b:a", "192k", str(master_audio)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    if progress_cb:
        progress_cb(82.0, "Compositing kinetic gold/red/teal pop-ups & encoding final 1080p MP4...")

    # Composite kinetic overlays + optional burned-in captions onto base_video + master_audio
    final_mp4 = out_dir / "final_video_1080p.mp4"
    ov_inputs = ["-i", str(base_video), "-i", str(master_audio)]
    filter_chains = []
    cur_label = "[0:v]"
    for idx, ov in enumerate(overlays):
        in_idx = idx + 2
        ov_inputs.extend(["-i", str(ov["png"])])
        nxt = f"[v{idx}]"
        st = max(0.0, float(ov["start"]))
        en = max(st + 0.4, float(ov["end"]))
        filter_chains.append(f"{cur_label}[{in_idx}:v]overlay=0:0:enable='between(t,{st:.2f},{en:.2f})'{nxt}")
        cur_label = nxt

    if burn_captions and all_words_global:
        srt_path = work_dir / "captions.srt"
        _write_srt(all_words_global, srt_path)
        esc_srt = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
        nxt = "[vcap]"
        style = "FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,MarginV=36"
        filter_chains.append(f"{cur_label}subtitles='{esc_srt}':force_style='{style}'{nxt}")
        cur_label = nxt

    cmd = [find_ffmpeg(), "-y", *ov_inputs]
    if filter_chains:
        cmd.extend(["-filter_complex", ";".join(filter_chains), "-map", cur_label, "-map", "1:a"])
    else:
        cmd.extend(["-map", "0:v", "-map", "1:a"])
    cmd.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(final_mp4),
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Build YouTube Export Package (No AI labels!)
    chapters_text = "\n".join(f"{_fmt_ts(t)} {lbl}" for t, lbl in chapter_timestamps)
    credits = [m.get("credit", "") for m in media_items if m.get("credit")]
    if music_credit:
        credits.append(music_credit)
    credits_unique = list(dict.fromkeys(credits))
    credits_text = "\n".join(f"- {c}" for c in credits_unique) if credits_unique else "- Built-in Theory Studio CC0 assets"

    description = (
        f"{script.get('description_hook', '')}\n\n"
        f"Chapters:\n{chapters_text}\n\n"
        f"Credits & Public Domain Sources:\n{credits_text}"
    )
    export_pkg = {
        "video_path": str(final_mp4),
        "duration_sec": round(total_dur, 2),
        "title": script.get("title", "Theory Essay"),
        "description": description,
        "chapters": [{"time": _fmt_ts(t), "label": lbl} for t, lbl in chapter_timestamps],
        "tags": script.get("tags", []),
        "credits": credits_unique,
    }
    (out_dir / "export_package.json").write_text(json.dumps(export_pkg, indent=2), encoding="utf-8")
    (out_dir / "youtube_metadata.txt").write_text(
        f"TITLE:\n{export_pkg['title']}\n\nDESCRIPTION:\n{description}\n\nTAGS:\n{', '.join(export_pkg['tags'])}\n",
        encoding="utf-8",
    )

    if progress_cb:
        progress_cb(100.0, "Render complete! 1080p MP4 & YouTube package ready.")
    return export_pkg
