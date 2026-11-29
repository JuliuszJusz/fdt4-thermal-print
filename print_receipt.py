"""Print a keepsake 'receipt' summarizing tonight's session on COM6."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_receipt(width: int = DEFAULT_WIDTH) -> Image.Image:
    height = 510
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 21)
        font_mono = ImageFont.truetype("consola.ttf", 15)
        font_bold = ImageFont.truetype("arialbd.ttf", 17)
    except OSError:
        font_title = ImageFont.load_default()
        font_mono = ImageFont.load_default()
        font_bold = ImageFont.load_default()

    y = 16
    draw.text((width // 2, y), "PARAGON FISKALNY", fill=0, font=font_title, anchor="ma")
    y += 28
    draw.text((width // 2, y), "SESJA: FDT4-0 & ANTIGRAVITY", fill=0, font=font_mono, anchor="ma")
    y += 20
    draw.text((width // 2, y), "26.11.2026  18:50 - 19:50", fill=0, font=font_mono, anchor="ma")
    y += 22
    draw.line([(16, y), (width - 16, y)], fill=0, width=2)
    y += 14

    items = [
        ("1x Kotek straznik rolki", "OK"),
        ("1x Komiks Klaudia & Juliusz", "38cm"),
        ("3x Pasy plakatu Barcelona", "HD"),
        ("1x Cukierek (High-Mode)", "MNIAM"),
        ("1x Labirynt 23x19", "START"),
        ("1x Regula 30 (Chaos)", "1BIT"),
        ("1x Fraktal Mandelbrota", "ZOOM"),
        ("1x Pulsar CP 1919", "FALE"),
    ]
    for name, val in items:
        draw.text((20, y), name, fill=0, font=font_mono, anchor="la")
        draw.text((width - 20, y), val, fill=0, font=font_mono, anchor="ra")
        y += 23

    y += 6
    draw.line([(16, y), (width - 16, y)], fill=0, width=2)
    y += 14
    draw.text((20, y), "SUMA:", fill=0, font=font_bold, anchor="la")
    draw.text((width - 20, y), "1 DOBRY WIECZOR", fill=0, font=font_bold, anchor="ra")
    y += 26
    draw.text((20, y), "PLATNOSC:", fill=0, font=font_mono, anchor="la")
    draw.text((width - 20, y), "CIEPLY PAPIER", fill=0, font=font_mono, anchor="ra")
    y += 30

    # Decorative pseudo-barcode
    rng = random.Random(2026)
    bx = 44
    while bx < width - 44:
        bw = rng.choice([2, 3, 5, 2, 4])
        if bx + bw < width - 44:
            draw.rectangle([bx, y, bx + bw - 1, y + 44], fill=0)
        bx += bw + rng.choice([2, 3, 4])

    y += 54
    draw.text((width // 2, y), "Do zobaczenia w kolejnym czacie!", fill=0, font=font_mono, anchor="ma")

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_receipt()
    out = Path(__file__).parent / "session_receipt.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
