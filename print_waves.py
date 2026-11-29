"""Print generative Joy-Division-style pulsar ridge waveforms on COM6."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_waves(width: int = DEFAULT_WIDTH) -> Image.Image:
    total_h = 430
    img = Image.new("L", (width, total_h), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 18)
        font_small = ImageFont.truetype("consola.ttf", 13)
    except OSError:
        font_title = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((width // 2, 12), "PULSAR CP 1919", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 34), "Fale radiowe na papierze", fill=0, font=font_small, anchor="ma")

    rng = random.Random(1919)
    num_lines = 30
    y_start = 86
    y_step = 10
    x_pad = 24

    for i in range(num_lines):
        base_y = y_start + i * y_step
        pts = []
        # 2-3 random Gaussian peaks per line, stronger in the center
        peaks = [
            (width * rng.uniform(0.32, 0.68), rng.uniform(14, 34), rng.uniform(12, 26))
            for _ in range(rng.randint(2, 3))
        ]
        for x in range(x_pad, width - x_pad + 1, 2):
            env = math.exp(-((x - width / 2) / (width * 0.24)) ** 2)
            disp = 0.0
            for px, amp, sig in peaks:
                disp += amp * math.exp(-((x - px) / sig) ** 2)
            noise = rng.uniform(-1.2, 1.2)
            y = base_y - (disp * env + noise)
            pts.append((x, y))

        # Hidden-line removal: fill polygon below the curve with white, then draw black curve
        poly = [(x_pad, base_y + 20)] + pts + [(width - x_pad, base_y + 20)]
        draw.polygon(poly, fill=255)
        draw.line(pts, fill=0, width=2)

    draw.text((width // 2, total_h - 26), "1.337 s  •  26.11.2026", fill=0, font=font_small, anchor="ma")
    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_waves()
    out = Path(__file__).parent / "pulsar_waves.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
