"""Print a Truchet tiles (quarter-circle arcs) geometric print on COM6."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_truchet(width: int = DEFAULT_WIDTH) -> Image.Image:
    tile = 24
    cols = width // tile  # 16
    rows = 16             # 384x384 square
    header_h = 46
    footer_h = 38
    total_h = header_h + rows * tile + footer_h

    img = Image.new("L", (width, total_h), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 18)
        font_small = ImageFont.truetype("consola.ttf", 13)
    except OSError:
        font_title = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((width // 2, 12), "KAFELKI TRUCHETA (16x16)", fill=0, font=font_title, anchor="ma")

    rng = random.Random(31415)
    y0 = header_h
    half = tile // 2
    for r in range(rows):
        for c in range(cols):
            x = c * tile
            y = y0 + r * tile
            if rng.random() < 0.5:
                # Top-left & bottom-right quarter-circle arcs
                draw.arc([x - half, y - half, x + half, y + half], 0, 90, fill=0, width=3)
                draw.arc([x + half, y + half, x + tile + half, y + tile + half], 180, 270, fill=0, width=3)
            else:
                # Top-right & bottom-left quarter-circle arcs
                draw.arc([x + half, y - half, x + tile + half, y + half], 90, 180, fill=0, width=3)
                draw.arc([x - half, y + half, x + half, y + tile + half], 270, 360, fill=0, width=3)

    draw.text((width // 2, y0 + rows * tile + 10), "2 stany -> ciagly labirynt", fill=0, font=font_small, anchor="ma")
    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_truchet()
    out = Path(__file__).parent / "truchet_tiles.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
