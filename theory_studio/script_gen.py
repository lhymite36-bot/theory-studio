from __future__ import annotations
import json
import re
import requests
from typing import Any

CURATED_HOT_TOPICS = [
    {
        "title": "Why Superman's First Enemies Were Machines, Not Men",
        "hook": "Look closely at the 1940s Fleischer Superman cartoons and you'll notice something strange: the strongest man alive isn't fighting gangsters — he's fighting runaway technology.",
        "tags": ["superman", "fleischer superman", "dc comics theory", "comic history", "video essay"],
    },
    {
        "title": "Why Batman's Real Superpower Isn't Money — It's Guilt",
        "hook": "Every billionaire in Gotham can buy armor and gadgets. Only one of them turns trauma into a weapon that terrifies gods.",
        "tags": ["batman", "dc theory", "gotham", "comic book essay", "psychology"],
    },
    {
        "title": "Why Doctor Doom Always Loses to the One Hero He Ignores",
        "hook": "Doctor Doom can outsmart Reed Richards and steal the power of gods, yet his empire always fractures from the one blind spot his ego refuses to calculate.",
        "tags": ["doctor doom", "marvel comics", "secret wars", "mcu theory", "video essay"],
    },
    {
        "title": "Why Metropolis (1927) Quietly Invented Every Sci-Fi Dystopia",
        "hook": "Nearly a century before modern cyberpunk, a single silent film built the visual blueprint for Blade Runner, Star Wars, and the Matrix.",
        "tags": ["metropolis", "sci-fi history", "film theory", "public domain cinema", "video essay"],
    },
    {
        "title": "Why Night of the Living Dead Broke Horror Forever",
        "hook": "In 1968, George Romero didn't just invent the modern zombie — he turned the real monster into the people trapped inside the house.",
        "tags": ["night of the living dead", "horror theory", "film essay", "classic cinema"],
    },
    {
        "title": "Why Golden Age Heroes Were Darker Than You Remember",
        "hook": "Before the Comics Code sanitized superheroes in 1954, the earliest comic panels were pulp noir thrillers with zero mercy.",
        "tags": ["golden age comics", "comic history", "superhero theory", "video essay"],
    },
]


def _call_gemini(api_key: str, prompt: str, temperature: float = 0.75) -> str:
    # Free tier models only: try gemini-2.5-flash then gemini-2.0-flash
    last_err = None
    for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        try:
            r = requests.post(url, json=payload, timeout=45)
            if r.status_code == 200:
                data = r.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]
            last_err = f"{model}: HTTP {r.status_code} {r.text[:200]}"
        except Exception as exc:
            last_err = f"{model}: {exc}"
    raise RuntimeError(f"Gemini free-tier request failed: {last_err}")


def suggest_hot_topics(api_key: str = "", niche: str = "movies and comics theories") -> list[dict]:
    if not api_key.strip():
        return CURATED_HOT_TOPICS
    prompt = f'''Suggest 6 high-retention YouTube video essay topics in the style of "The Twisted Takes" about {niche}.
Each topic should be a deep, intriguing theory or hidden-meaning breakdown about movies, superheroes, or classic/modern comics.
Return a JSON array of objects with keys: "title", "hook" (1-2 punchy sentences), "tags" (array of 5 strings).'''
    try:
        raw = _call_gemini(api_key.strip(), prompt, temperature=0.85)
        parsed = json.loads(raw)
        if isinstance(parsed, list) and parsed:
            return parsed[:6]
    except Exception:
        pass
    return CURATED_HOT_TOPICS


def generate_script(
    topic: str,
    api_key: str = "",
    target_minutes: float = 5.0,
    channel_name: str = "THEORY STUDIO",
) -> dict[str, Any]:
    """Generate a Twisted-Takes-structured script with cold open, chapters, kinetic pop-ups, and picture cues."""
    num_chapters = 2 if target_minutes <= 2.0 else (3 if target_minutes <= 4.0 else 5)
    target_words = max(160, int(target_minutes * 165))

    if api_key.strip():
        prompt = f'''You are writing a faceless movie & comics theory video essay in the exact style of "The Twisted Takes".
Topic: {topic}
Target length: ~{target_minutes:.1f} minutes (~{target_words} words total).
Number of chapters: {num_chapters}.

Style rules:
- Cold Open (first ~20-40 seconds): Start immediately with a paradox or contradiction ("Look closely at... and you'll notice something that doesn't make sense."). End with a sharp thesis question.
- Deep, calm, cinematic documentary tone. Short punchy sentences mixed with analytical depth. No filler ("Hey guys, welcome back!").
- Every chapter has:
  - "number": "01", "02", etc.
  - "title": Short dramatic 1-3 word title (e.g., "THE SCAR", "THE MASK", "THE TRAP").
  - "narration": Full spoken script for that chapter.
  - "popups": 2-4 kinetic center pop-up words/phrases that appear EXACTLY when spoken in the narration. Each has: "trigger_phrase" (exact 1-3 words from narration), "display_text" (ALL CAPS ending with period, e.g. "NO LEVERAGE."), "color" ("gold" | "red" | "teal").
  - "callout": Optional left-aligned highlight callout card with "eyebrow" (e.g. "THE REVEAL"), "line1" (e.g. "EVERY HERO REWRITTEN"), "highlight" (e.g. "INTO LOYALTY."), "color" ("gold" | "red").
  - "picture_cue": Suggested visual/comic still caption (e.g. "TWO-STAGE TRAP") and recommended picture style ("framed_crimson" | "framed_gold" | "ken_burns" | "slide_panel" | "spotlight" | "pointer_arrow" | "vs_split").
- Ending: Memorable closing thesis line.

Return ONLY valid JSON with this exact structure:
{{
  "title": "Compelling YouTube title",
  "channel_name": "{channel_name}",
  "thumbnail": {{
    "top_italic": "won't",
    "bottom_bold": "KNEEL."
  }},
  "cold_open": {{
    "narration": "...",
    "popups": [{{"trigger_phrase": "...", "display_text": "MAKES NO SENSE.", "color": "red"}}],
    "callout": {{"eyebrow": "...", "line1": "...", "highlight": "...", "color": "gold"}}
  }},
  "chapters": [
    {{
      "number": "01",
      "title": "...",
      "narration": "...",
      "popups": [...],
      "callout": {{...}},
      "picture_cue": {{"caption": "...", "style": "framed_crimson"}}
    }}
  ],
  "description_hook": "2-sentence YouTube description intro",
  "tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6"]
}}'''
        try:
            raw = _call_gemini(api_key.strip(), prompt, temperature=0.75)
            # Strip markdown fences if any
            fence = chr(96) * 3
            raw = re.sub(r"^" + fence + r"(?:json)?s*|s*" + fence + r"$", "", raw.strip())
            data = json.loads(raw)
            if "cold_open" in data and "chapters" in data:
                return data
        except Exception:
            pass

    # Built-in high-craft template fallback when offline or without API key
    clean_topic = topic.strip() or "Why Superman's First Enemies Were Machines, Not Men"
    return {
        "title": clean_topic,
        "channel_name": channel_name,
        "thumbnail": {
            "top_italic": "never",
            "bottom_bold": "BROKE.",
        },
        "cold_open": {
            "narration": (
                f"Look closely at {clean_topic}, and you'll notice something that doesn't make sense. "
                "Most viewers see a simple spectacle of power on the surface. "
                "But buried underneath the action is a psychological pattern that changes the entire story. "
                "Every threat was engineered to break the hero's will — except one thing never gave in."
            ),
            "popups": [
                {"trigger_phrase": "doesn't make sense", "display_text": "MAKES NO SENSE.", "color": "red"},
                {"trigger_phrase": "never gave in", "display_text": "EXCEPT ONE.", "color": "gold"},
            ],
            "callout": {
                "eyebrow": "THE PARADOX",
                "line1": "POWER WITHOUT",
                "highlight": "CONTROL.",
                "color": "gold",
            },
        },
        "chapters": [
            {
                "number": "01",
                "title": "THE ILLUSION",
                "narration": (
                    "To understand why this theory holds together, you have to strip away the noise and look at the original blueprint. "
                    "When the stakes escalate, brute strength stops being the real battlefield. "
                    "The villain isn't trying to destroy the body — they are trying to erase the symbol behind it. "
                    "Once you see that shift, every single frame of the story plays like a carefully laid trap."
                ),
                "popups": [
                    {"trigger_phrase": "erase the symbol", "display_text": "ERASED.", "color": "red"},
                    {"trigger_phrase": "carefully laid trap", "display_text": "THE TRAP.", "color": "teal"},
                ],
                "callout": {
                    "eyebrow": "CHAPTER ONE",
                    "line1": "NOT JUST FORCE",
                    "highlight": "PSYCHOLOGICAL WAR.",
                    "color": "red",
                },
                "picture_cue": {"caption": "THE ORIGINAL BLUEPRINT", "style": "framed_crimson"},
            },
            {
                "number": "02",
                "title": "UNCONTROLLABLE",
                "narration": (
                    "That is the fatal miscalculation every tyrant makes. "
                    "You can build an unstoppable machine, rewrite the rules of the world, and corner a hero with zero leverage left. "
                    "Yet the moment the mask comes off, the one thing no empire can manufacture is resolve. "
                    "And that is why the story endures — because the one variable they could never control was never the power itself."
                ),
                "popups": [
                    {"trigger_phrase": "zero leverage", "display_text": "NO LEVERAGE.", "color": "gold"},
                    {"trigger_phrase": "never control", "display_text": "UNCONTROLLABLE.", "color": "gold"},
                ],
                "callout": {
                    "eyebrow": "THE VERDICT",
                    "line1": "THE ONE HERO",
                    "highlight": "WHO WON'T KNEEL.",
                    "color": "gold",
                },
                "picture_cue": {"caption": "ZERO LEVERAGE", "style": "framed_gold"},
            },
        ],
        "description_hook": (
            f"A deep-dive movie and comics theory breakdown exploring {clean_topic} — "
            "the hidden architecture, character psychology, and the twist most viewers miss."
        ),
        "tags": [
            "movie theory",
            "comic book essay",
            "video essay",
            "hidden meaning",
            "superhero analysis",
            "cinema breakdown",
        ],
    }
