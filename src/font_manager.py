from __future__ import annotations

from pathlib import Path


def choose_font(style: dict, fonts_dir: Path) -> dict:
    bold = bool(style.get("bold"))
    italic = bool(style.get("italic"))
    preferred_font = style.get("font", "Helvetica")

    filename = "NotoSans-Regular.ttf"
    builtin = "helv"
    if bold and italic:
        filename = "NotoSans-BoldItalic.ttf"
        builtin = "hebi"
    elif bold:
        filename = "NotoSans-Bold.ttf"
        builtin = "hebo"
    elif italic:
        filename = "NotoSans-Italic.ttf"
        builtin = "heit"

    font_path = fonts_dir / filename
    return {
        "original_font": preferred_font,
        "fontname": builtin,
        "fontfile": str(font_path) if font_path.exists() else None,
        "size": float(style.get("size", 12.0)),
    }
