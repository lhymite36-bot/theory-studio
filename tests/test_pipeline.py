from pathlib import Path
from PIL import Image
from theory_studio.script_gen import generate_script
from theory_studio.picture_styles import PICTURE_STYLES, render_picture_style, render_chapter_card, render_keyword_overlay, render_left_callout_overlay, render_end_screen
from theory_studio.thumbnail_maker import generate_thumbnail


def test_script_structure():
    sc = generate_script("Why Superman's First Enemies Were Machines, Not Men", target_minutes=1.5)
    assert "cold_open" in sc
    assert len(sc["chapters"]) >= 2
    assert sc["thumbnail"]["bottom_bold"]


def test_all_picture_styles(tmp_path: Path):
    img = Image.new("RGB", (800, 600), (40, 80, 120))
    p1 = tmp_path / "comic1.jpg"
    p2 = tmp_path / "comic2.jpg"
    img.save(p1)
    img.save(p2)
    for ps in PICTURE_STYLES:
        out = render_picture_style(ps["id"], p1, caption="TWO-STAGE TRAP", second_image_path=p2, right_caption="DESECRATION")
        assert out.size == (1920, 1080)


def test_cards_and_thumbnail(tmp_path: Path):
    assert render_chapter_card("01", "THE SCAR").size == (1920, 1080)
    assert render_keyword_overlay("AMNESIA.", "teal").size == (1920, 1080)
    assert render_left_callout_overlay("BATTLEWORLD", "EVERY HERO REWRITTEN", "INTO LOYALTY.", "gold").size == (1920, 1080)
    assert render_end_screen("THEORY STUDIO").size == (1920, 1080)
    th = generate_thumbnail(tmp_path / "thumb.png", "won't", "KNEEL.")
    assert th.exists() and th.stat().st_size > 5000
