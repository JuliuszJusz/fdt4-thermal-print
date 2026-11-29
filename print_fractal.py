"""Print a zoomed-in Mandelbrot fractal (Seahorse Valley) with Atkinson dithering on COM6."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import (
    DEFAULT_FEED,
    DEFAULT_PORT,
    DEFAULT_WIDTH,
    atkinson_dither,
    image_to_escpos_bands,
    send_escpos,
)


def build_fractal(width: int = DEFAULT_WIDTH) -> Image.Image:
    frac_h = 340
    header_h = 56
    footer_h = 40
    total_h = header_h + frac_h + footer_h

    # Seahorse Valley zoom
    cx, cy = -0.743643887037151, 0.131825904205330
    span_x = 0.008
    span_y = span_x * (frac_h / width)
    max_iter = 96

    frac_img = Image.new("L", (width, frac_h), 255)
    pixels = []
    for py in range(frac_h):
        y0 = cy + (py / frac_h - 0.5) * span_y
        for px in range(width):
            x0 = cx + (px / width - 0.5) * span_x
            x, y = 0.0, 0.0
            it = 0
            while x * x + y * y <= 4.0 and it < max_iter:
                x, y = x * x - y * y + x0, 2.0 * x * y + y0
                it += 1
            if it == max_iter:
                pixels.append(0)
            else:
                # Smooth grayscale + high-contrast banding for crisp thermal dithering
                t = it / max_iter
                val = int(255 * (0.5 + 0.5 * math.cos(14.0 * t)))
                pixels.append(val)
    frac_img.putdata(pixels)
    frac_bw = atkinson_dither(frac_img)

    img = Image.new("1", (width, total_h), 1)
    img.paste(frac_bw, (0, header_h))
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 19)
        font_small = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((width // 2, 12), "DOLINA KONIKOW MORSKICH", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 36), "Fraktal Mandelbrota (Atkinson)", fill=0, font=font_small, anchor="ma")
    draw.text((width // 2, header_h + frac_h + 12), "z = z^2 + c  •  26.11.2026", fill=0, font=font_small, anchor="ma")

    return img


def main() -> None:
    img = build_fractal()
    out = Path(__file__).parent / "mandelbrot_spiral.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
