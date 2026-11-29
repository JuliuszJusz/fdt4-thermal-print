"""Print a retro 8-bit pixel-art arcade scene on COM6."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos

ALIEN_1 = [
    "..#.....#..",
    "...#...#...",
    "..#######..",
    ".##.###.##.",
    "###########",
    "#.#######.#",
    "#.#.....#.#",
    "...##.##...",
]

ALIEN_2 = [
    "....##....",
    "...####...",
    "..######..",
    ".##.##.##.",
    "##########",
    "..#.##.#..",
    ".#......#.",
    "..#....#..",
]

SHIP = [
    ".....#.....",
    "....###....",
    "....###....",
    ".#########.",
    "###########",
    "###########",
]


def draw_sprite(draw: ImageDraw.ImageDraw, sprite: list[str], x0: int, y0: int, px: int) -> None:
    for r, row in enumerate(sprite):
        for c, ch in enumerate(row):
            if ch == "#":
                x = x0 + c * px
                y = y0 + r * px
                draw.rectangle([x, y, x + px - 1, y + px - 1], fill=0)


def build_arcade(width: int = DEFAULT_WIDTH) -> Image.Image:
    height = 380
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_hud = ImageFont.truetype("consola.ttf", 16)
    except OSError:
        font_hud = ImageFont.load_default()

    # Outer arcade bezel
    draw.rectangle([6, 6, width - 7, height - 7], outline=0, width=3)
    draw.text((20, 16), "SCORE: 04200", fill=0, font=font_hud, anchor="la")
    draw.text((width - 20, 16), "HI: 09999", fill=0, font=font_hud, anchor="ra")
    draw.line([(10, 40), (width - 10, 40)], fill=0, width=2)

    # Stars
    rng = random.Random(8080)
    for _ in range(36):
        sx = rng.randint(18, width - 18)
        sy = rng.randint(52, height - 80)
        draw.rectangle([sx, sy, sx + 1, sy + 1], fill=0)

    # Row 1: 4x Alien 1
    px = 4
    for i in range(4):
        draw_sprite(draw, ALIEN_1, 34 + i * 86, 62, px)

    # Row 2: 4x Alien 2
    for i in range(4):
        draw_sprite(draw, ALIEN_2, 36 + i * 86, 122, px)

    # Laser beam
    lx = width // 2
    for ly in range(180, 290, 22):
        draw.rectangle([lx - 2, ly, lx + 2, ly + 12], fill=0)

    # Player ship
    draw_sprite(draw, SHIP, width // 2 - (11 * 5) // 2, height - 66, 5)
    draw.line([(16, height - 24), (width - 16, height - 24)], fill=0, width=2)

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_arcade()
    out = Path(__file__).parent / "arcade_8bit.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
