"""Print Wolfram's Rule 30 cellular automaton (chaos emerging from a single bit) on COM6."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def build_rule30(width: int = DEFAULT_WIDTH) -> Image.Image:
    cell_px = 2
    cols = width // cell_px  # 192 cells
    rows = 160               # 320 px tall

    header_h = 64
    footer_h = 46
    total_h = header_h + rows * cell_px + footer_h

    img = Image.new("L", (width, total_h), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 19)
        font_small = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw.text((width // 2, 14), "REGULA 30: CHAOS Z 1 BITA", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 40), "Automat komorkowy (192x160)", fill=0, font=font_small, anchor="ma")

    state = [0] * cols
    state[cols // 2] = 1

    y0 = header_h
    for r in range(rows):
        for c, val in enumerate(state):
            if val:
                x = c * cell_px
                y = y0 + r * cell_px
                draw.rectangle([x, y, x + cell_px - 1, y + cell_px - 1], fill=0)
        # Next generation: Rule 30 = left XOR (center OR right)
        nxt = [0] * cols
        for c in range(cols):
            left = state[c - 1] if c > 0 else 0
            center = state[c]
            right = state[c + 1] if c < cols - 1 else 0
            nxt[c] = left ^ (center | right)
        state = nxt

    draw.text((width // 2, y0 + rows * cell_px + 14), "1 bit -> nieskonczona zlozonosc", fill=0, font=font_small, anchor="ma")
    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_rule30()
    out = Path(__file__).parent / "rule30.png"
    img.save(out)
    bands = image_to_escpos_bands(img)
    print(f"Printing ({img.width}x{img.height} px) to {DEFAULT_PORT}...")
    send_escpos(DEFAULT_PORT, bands, feed_lines=DEFAULT_FEED)
    print("Printed!")


if __name__ == "__main__":
    main()
