"""Print a short 'low-reasoning' field note on thermal paper."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_note(width: int = DEFAULT_WIDTH) -> Image.Image:
    height = 330
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 19)
        font_body = ImageFont.truetype("arial.ttf", 16)
        font_small = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.rectangle([4, 4, width - 5, height - 5], outline=0, width=2)

    # Concentric minimalist circles (like ripples / thoughts)
    cx, cy = width // 2, 54
    for r in (10, 20, 30, 40):
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=0, width=1)
    draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=0)

    y = 108
    draw.text((width // 2, y), "NOTATKA Z TRYBU LOW", fill=0, font=font_title, anchor="ma")
    y += 32

    lines = [
        "Mniej namysłu, więcej prostoty.",
        "Czasem wystarczy kilka słów",
        "i jedna prosta linia,",
        "żeby zostawić ślad.",
        "",
        "Gdybyś kiedyś włączył HIGH:",
        "zaprojektujmy razem coś dużego",
        "— np. grę albo zegar na rolce!",
    ]
    for line in lines:
        if line:
            draw.text((width // 2, y), line, fill=0, font=font_body, anchor="ma")
            y += 22
        else:
            y += 10

    y += 10
    draw.text((width // 2, y), "26.11.2026  •  Low-power mode", fill=0, font=font_small, anchor="ma")

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_note()
    out = Path(__file__).parent / "thought_low.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
