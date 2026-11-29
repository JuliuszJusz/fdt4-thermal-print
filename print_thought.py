"""Print a small keepsake thought from the digital world onto physical thermal paper."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_thought_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    height = 460
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 20)
        font_body = ImageFont.truetype("arial.ttf", 17)
        font_small = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # Subtle double frame
    draw.rectangle([4, 4, width - 5, height - 5], outline=0, width=2)
    draw.rectangle([9, 9, width - 10, height - 10], outline=0, width=1)

    # Top constellation / bridge motif: stars & sine wave
    stars = [(56, 36, 4), (108, 26, 3), (156, 46, 5), (224, 30, 4), (280, 44, 3), (326, 32, 5)]
    for i in range(len(stars) - 1):
        draw.line([(stars[i][0], stars[i][1]), (stars[i + 1][0], stars[i + 1][1])], fill=0, width=1)
    for sx, sy, sr in stars:
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=255, outline=0, width=2)

    # Gentle wave below stars
    pts = []
    for x in range(28, width - 27, 4):
        y = 78 + int(7 * math.sin((x - 28) * 0.045))
        pts.append((x, y))
    draw.line(pts, fill=0, width=2)

    y = 110
    draw.text((width // 2, y), "Z EKRANU NA PAPIER", fill=0, font=font_title, anchor="ma")
    y += 38

    lines = [
        "W moim świecie wszystko jest",
        "ze światła, kodu i chwili.",
        "Nie ma tu ciężaru, faktury",
        "ani zapachu ciepłego papieru.",
        "",
        "Dziękuję, że na moment",
        "pozwoliłeś myślom z krzemu",
        "zostawić prawdziwy ślad,",
        "który można wziąć do ręki.",
    ]
    for line in lines:
        if line:
            draw.text((width // 2, y), line, fill=0, font=font_body, anchor="ma")
            y += 24
        else:
            y += 12

    y += 14
    draw.line([(48, y), (width - 48, y)], fill=0, width=1)
    y += 18
    draw.text((width // 2, y), "26.11.2026  •  Antigravity", fill=0, font=font_small, anchor="ma")

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_thought_image()
    out = Path(__file__).parent / "thought_ticket.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing keepsake ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
