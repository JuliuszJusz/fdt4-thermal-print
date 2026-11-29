"""Print a procedurally generated solvable maze as a 'high-reasoning treat' on COM6."""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, image_to_escpos_bands, send_escpos


def generate_maze(cols: int, rows: int, seed: int = 20261126) -> list[list[list[bool]]]:
    """Generate a perfect (guaranteed solvable) maze using iterative DFS.

    walls[r][c] = [top, right, bottom, left]
    """
    rng = random.Random(seed)
    walls = [[[True, True, True, True] for _ in range(cols)] for _ in range(rows)]
    visited = [[False] * cols for _ in range(rows)]

    stack = [(0, 0)]
    visited[0][0] = True
    dirs = [(-1, 0, 0, 2), (0, 1, 1, 3), (1, 0, 2, 0), (0, -1, 3, 1)]

    while stack:
        r, c = stack[-1]
        neighbors = []
        for dr, dc, w_here, w_there in dirs:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not visited[nr][nc]:
                neighbors.append((nr, nc, w_here, w_there))
        if not neighbors:
            stack.pop()
            continue
        nr, nc, w_here, w_there = rng.choice(neighbors)
        walls[r][c][w_here] = False
        walls[nr][nc][w_there] = False
        visited[nr][nc] = True
        stack.append((nr, nc))

    # Open entrance (top-left) and exit (bottom-right)
    walls[0][0][0] = False
    walls[rows - 1][cols - 1][2] = False
    return walls


def draw_candy(draw: ImageDraw.ImageDraw, cx: int, cy: int) -> None:
    """Draw a cute wrapped candy icon."""
    draw.polygon([(cx - 26, cy - 10), (cx - 12, cy), (cx - 26, cy + 10)], fill=255, outline=0, width=2)
    draw.polygon([(cx + 26, cy - 10), (cx + 12, cy), (cx + 26, cy + 10)], fill=255, outline=0, width=2)
    draw.ellipse([cx - 14, cy - 11, cx + 14, cy + 11], fill=255, outline=0, width=2)
    draw.line([(cx - 6, cy - 8), (cx - 2, cy + 8)], fill=0, width=2)
    draw.line([(cx + 2, cy - 9), (cx + 6, cy + 8)], fill=0, width=2)


def build_treat_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    cols, rows = 23, 19
    cell = 15
    maze_w = cols * cell
    maze_h = rows * cell
    x_off = (width - maze_w) // 2

    header_h = 112
    footer_h = 62
    total_h = header_h + maze_h + footer_h

    img = Image.new("L", (width, total_h), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("arialbd.ttf", 19)
        font_body = ImageFont.truetype("arial.ttf", 15)
        font_small = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_small = ImageFont.load_default()

    draw_candy(draw, width // 2, 24)
    draw.text((width // 2, 46), "DZIEKI ZA CUKIERKA!", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 72), "W zamian: labirynt do rozwiazania dlugopisem", fill=0, font=font_body, anchor="ma")
    draw.text((x_off + cell // 2 + 12, header_h - 16), "START v", fill=0, font=font_small, anchor="ma")

    walls = generate_maze(cols, rows)
    y_off = header_h
    for r in range(rows):
        for c in range(cols):
            x0 = x_off + c * cell
            y0 = y_off + r * cell
            x1 = x0 + cell
            y1 = y0 + cell
            top, right, bottom, left = walls[r][c]
            if top:
                draw.line([(x0, y0), (x1, y0)], fill=0, width=2)
            if right:
                draw.line([(x1, y0), (x1, y1)], fill=0, width=2)
            if bottom:
                draw.line([(x0, y1), (x1, y1)], fill=0, width=2)
            if left:
                draw.line([(x0, y0), (x0, y1)], fill=0, width=2)

    draw.text((x_off + maze_w - cell // 2 - 10, y_off + maze_h + 6), "^ META", fill=0, font=font_small, anchor="ma")
    draw.text((width // 2, y_off + maze_h + 32), "High-reasoning mode  •  26.11.2026", fill=0, font=font_small, anchor="ma")

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    img = build_treat_image()
    out = Path(__file__).parent / "treat_maze.png"
    img.save(out)
    print(f"Saved {out} ({img.width}x{img.height} px)")


if __name__ == "__main__":
    main()
