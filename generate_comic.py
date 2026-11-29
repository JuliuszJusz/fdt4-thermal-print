"""Generate a 10-frame 1-bit line-art comic strip (384px wide, <=60cm) for FDT4-0."""

from __future__ import annotations

import math
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 384
MARGIN = 6
INNER_W = WIDTH - 2 * MARGIN
GAP = 14


def load_fonts():
    try:
        title = ImageFont.truetype("arialbd.ttf", 24)
        badge = ImageFont.truetype("arialbd.ttf", 16)
        caption = ImageFont.truetype("arial.ttf", 17)
        small = ImageFont.truetype("arialbd.ttf", 14)
        return title, badge, caption, small
    except OSError:
        d = ImageFont.load_default()
        return d, d, d, d


FONT_TITLE, FONT_BADGE, FONT_CAP, FONT_SMALL = load_fonts()


def draw_person(draw: ImageDraw.ImageDraw, cx: int, cy: int, scale: float = 1.0, hair: str = "long", happy: bool = True, pose: str = "stand"):
    """Draw a cute comic character centered near (cx, cy) = head center."""
    r = int(16 * scale)
    # Head
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255, outline=0, width=3)
    # Hair
    if hair == "long":
        draw.arc([cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 14], 160, 380, fill=0, width=4)
        draw.line([(cx - r - 2, cy), (cx - r - 5, cy + int(22 * scale))], fill=0, width=3)
        draw.line([(cx + r + 2, cy), (cx + r + 5, cy + int(22 * scale))], fill=0, width=3)
    else:
        draw.arc([cx - r - 2, cy - r - 4, cx + r + 2, cy + r], 190, 350, fill=0, width=4)

    # Eyes
    ey = cy - int(2 * scale)
    ex = int(5 * scale)
    draw.ellipse([cx - ex - 2, ey - 2, cx - ex + 2, ey + 2], fill=0)
    draw.ellipse([cx + ex - 2, ey - 2, cx + ex + 2, ey + 2], fill=0)
    # Mouth
    if happy:
        draw.arc([cx - 6, cy + 1, cx + 6, cy + 10], 10, 170, fill=0, width=2)
    else:
        draw.arc([cx - 6, cy + 5, cx + 6, cy + 13], 190, 350, fill=0, width=2)

    # Body
    neck_y = cy + r
    hip_y = neck_y + int(28 * scale)
    if pose == "sit":
        draw.line([(cx, neck_y), (cx, hip_y)], fill=0, width=3)
        draw.line([(cx, hip_y), (cx + int(16 * scale), hip_y + int(4 * scale))], fill=0, width=3)
        draw.line([(cx + int(16 * scale), hip_y + int(4 * scale)), (cx + int(18 * scale), hip_y + int(18 * scale))], fill=0, width=3)
        draw.line([(cx, neck_y + 8), (cx + int(18 * scale), neck_y + 12)], fill=0, width=3)
    elif pose == "run":
        draw.line([(cx, neck_y), (cx - 4, hip_y)], fill=0, width=3)
        # Running legs
        draw.line([(cx - 4, hip_y), (cx + 14, hip_y + 12), (cx + 8, hip_y + 26)], fill=0, width=3)
        draw.line([(cx - 4, hip_y), (cx - 18, hip_y + 14), (cx - 26, hip_y + 20)], fill=0, width=3)
        # Running arms
        draw.line([(cx, neck_y + 8), (cx + 16, neck_y + 2), (cx + 22, neck_y - 6)], fill=0, width=3)
        draw.line([(cx, neck_y + 8), (cx - 16, neck_y + 14)], fill=0, width=3)
    else:
        draw.line([(cx, neck_y), (cx, hip_y)], fill=0, width=3)
        draw.line([(cx, hip_y), (cx - int(10 * scale), hip_y + int(22 * scale))], fill=0, width=3)
        draw.line([(cx, hip_y), (cx + int(10 * scale), hip_y + int(22 * scale))], fill=0, width=3)
        draw.line([(cx, neck_y + 8), (cx - int(14 * scale), neck_y + 18)], fill=0, width=3)
        draw.line([(cx, neck_y + 8), (cx + int(14 * scale), neck_y + 18)], fill=0, width=3)


def draw_heart(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int = 12, filled: bool = False):
    pts = []
    for t_deg in range(0, 360, 10):
        t = math.radians(t_deg)
        x = 16 * (math.sin(t) ** 3)
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * size / 16, cy + y * size / 16))
    draw.polygon(pts, fill=0 if filled else 255, outline=0, width=2)


def art_1(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Bus 'Okejka' spod Olsztyna + książki do nauki."""
    # Road
    ry = y0 + h - 22
    d.line([(x0 + 10, ry), (x0 + w - 10, ry)], fill=0, width=2)
    # Bus body
    bx, by, bw, bh = x0 + 34, ry - 92, 190, 76
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=255, outline=0, width=3)
    # Windows
    for wx in range(bx + 12, bx + bw - 44, 34):
        d.rectangle([wx, by + 10, wx + 26, by + 34], outline=0, width=2)
    # Front windshield
    d.polygon([(bx + bw - 34, by + 10), (bx + bw - 8, by + 10), (bx + bw - 4, by + 36), (bx + bw - 34, by + 36)], outline=0, width=2)
    # Wheels
    for cx in (bx + 38, bx + bw - 38):
        d.ellipse([cx - 14, ry - 18, cx + 14, ry + 6], fill=255, outline=0, width=3)
        d.ellipse([cx - 5, ry - 9, cx + 5, ry - 3], fill=0)
    # Label OKEJKA
    d.text((bx + 76, by + 48), "OKEJKA", fill=0, font=FONT_BADGE, anchor="ma")
    # Signpost "OLSZTYN"
    sx = x0 + 250
    d.line([(sx, ry), (sx, ry - 86)], fill=0, width=3)
    d.rectangle([sx - 10, ry - 88, sx + 74, ry - 64], fill=255, outline=0, width=2)
    d.text((sx + 32, ry - 82), "OLSZTYN", fill=0, font=FONT_SMALL, anchor="ma")
    # Stack of books on right
    for i, off in enumerate((0, -14, -28)):
        d.rectangle([x0 + 286, ry + off - 12, x0 + 340, ry + off], fill=255, outline=0, width=2)


def art_2(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Windsurfing na jeziorze Roś."""
    # Waves
    for wy in (y0 + h - 38, y0 + h - 22):
        for wx in range(x0 + 12, x0 + w - 28, 28):
            d.arc([wx, wy - 8, wx + 28, wy + 8], 0, 180, fill=0, width=2)
    # Sun
    d.ellipse([x0 + 28, y0 + 18, x0 + 68, y0 + 58], outline=0, width=3)
    # Board
    by = y0 + h - 46
    d.polygon([(x0 + 95, by), (x0 + 250, by - 4), (x0 + 265, by + 6), (x0 + 100, by + 8)], fill=255, outline=0, width=3)
    # Mast & Sail
    mx = x0 + 175
    d.line([(mx, by), (mx + 12, y0 + 16)], fill=0, width=3)
    d.polygon([(mx + 12, y0 + 16), (mx + 88, y0 + 96), (mx + 8, by - 14)], fill=255, outline=0, width=3)
    d.line([(mx + 6, y0 + 78), (mx + 66, y0 + 90)], fill=0, width=2)
    # Klaudia on board
    draw_person(d, x0 + 145, y0 + 78, scale=0.85, hair="long", happy=True)
    d.text((x0 + 305, y0 + 28), "JEZ. ROS", fill=0, font=FONT_SMALL, anchor="ma")


def art_3(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Tenis, malarstwo, teatr, fizyka, wrotki / rollerderby."""
    # 1. Tennis racket (top-left)
    d.ellipse([x0 + 26, y0 + 18, x0 + 68, y0 + 68], outline=0, width=3)
    for gx in range(x0 + 36, x0 + 62, 8):
        d.line([(gx, y0 + 22), (gx, y0 + 64)], fill=0, width=1)
    for gy in range(y0 + 28, y0 + 60, 8):
        d.line([(x0 + 30, gy), (x0 + 64, gy)], fill=0, width=1)
    d.line([(x0 + 47, y0 + 68), (x0 + 47, y0 + 96)], fill=0, width=4)
    d.ellipse([x0 + 72, y0 + 34, x0 + 86, y0 + 48], outline=0, width=2)

    # 2. Painter palette (top-center)
    d.ellipse([x0 + 128, y0 + 24, x0 + 216, y0 + 84], fill=255, outline=0, width=3)
    for px, py in ((146, 42), (166, 36), (188, 42), (196, 62)):
        d.ellipse([x0 + px - 5, y0 + py - 5, x0 + px + 5, y0 + py + 5], fill=0)
    d.ellipse([x0 + 146, y0 + 60, x0 + 160, y0 + 72], fill=255, outline=0, width=2)

    # 3. Theater masks (top-right)
    d.rounded_rectangle([x0 + 252, y0 + 20, x0 + 294, y0 + 68], radius=12, fill=255, outline=0, width=3)
    d.arc([x0 + 262, y0 + 42, x0 + 284, y0 + 56], 10, 170, fill=0, width=2)
    d.rounded_rectangle([x0 + 288, y0 + 34, x0 + 330, y0 + 82], radius=12, fill=255, outline=0, width=3)
    d.arc([x0 + 298, y0 + 60, x0 + 320, y0 + 72], 190, 350, fill=0, width=2)

    # 4. Physics atom (bottom-left)
    ax, ay = x0 + 86, y0 + 145
    d.ellipse([ax - 5, ay - 5, ax + 5, ay + 5], fill=0)
    d.ellipse([ax - 38, ay - 14, ax + 38, ay + 14], outline=0, width=2)
    d.ellipse([ax - 14, ay - 38, ax + 14, ay + 38], outline=0, width=2)

    # 5. Roller skate / derby (bottom-right)
    sx, sy = x0 + 210, y0 + 114
    d.polygon([(sx, sy), (sx + 28, sy), (sx + 32, sy + 32), (sx + 66, sy + 38), (sx + 66, sy + 52), (sx, sy + 52)], fill=255, outline=0, width=3)
    for wx in (sx + 10, sx + 28, sx + 44, sx + 58):
        d.ellipse([wx - 6, sy + 52, wx + 6, sy + 64], fill=255, outline=0, width=3)
    d.text((sx + 92, sy + 20), "DERBY!", fill=0, font=FONT_SMALL, anchor="ma")


def art_4(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Delegacja do Barcelony - samolot + wieże Sagrada Familia."""
    # Airplane
    d.polygon([(x0 + 42, y0 + 46), (x0 + 128, y0 + 46), (x0 + 148, y0 + 56), (x0 + 122, y0 + 62), (x0 + 42, y0 + 62)], fill=255, outline=0, width=3)
    d.polygon([(x0 + 82, y0 + 46), (x0 + 66, y0 + 22), (x0 + 96, y0 + 46)], fill=255, outline=0, width=2)
    d.polygon([(x0 + 84, y0 + 62), (x0 + 68, y0 + 84), (x0 + 100, y0 + 62)], fill=255, outline=0, width=2)
    d.polygon([(x0 + 42, y0 + 46), (x0 + 30, y0 + 28), (x0 + 54, y0 + 46)], fill=255, outline=0, width=2)
    d.text((x0 + 88, y0 + 96), "-> BCN", fill=0, font=FONT_BADGE, anchor="ma")

    # Sagrada Familia stylized towers
    gy = y0 + h - 18
    d.line([(x0 + 16, gy), (x0 + w - 16, gy)], fill=0, width=2)
    for idx, tx in enumerate((206, 238, 270, 302)):
        th = 115 if idx in (1, 2) else 92
        d.polygon([(x0 + tx - 10, gy), (x0 + tx - 5, gy - th), (x0 + tx, gy - th - 16), (x0 + tx + 5, gy - th), (x0 + tx + 10, gy)], fill=255, outline=0, width=2)
    d.text((x0 + 254, y0 + 16), "BARCELONA", fill=0, font=FONT_SMALL, anchor="ma")


def art_5(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Poranny bieg brzegiem morza, słońce, palmy."""
    # Sun rising over sea
    sy = y0 + 108
    d.line([(x0 + 16, sy), (x0 + w - 16, sy)], fill=0, width=2)
    d.arc([x0 + 230, sy - 42, x0 + 314, sy + 42], 180, 360, fill=0, width=3)
    # Waves
    for wx in range(x0 + 180, x0 + w - 34, 26):
        d.arc([wx, sy + 10, wx + 26, sy + 24], 0, 180, fill=0, width=2)
    # Palm tree
    d.line([(x0 + 52, y0 + h - 16), (x0 + 62, y0 + 44)], fill=0, width=4)
    for ang in (-35, 10, 145, 195):
        rad = math.radians(ang)
        d.line([(x0 + 62, y0 + 44), (x0 + 62 + int(34 * math.cos(rad)), y0 + 44 + int(20 * math.sin(rad)))], fill=0, width=3)
    # Running Klaudia
    draw_person(d, x0 + 150, y0 + 96, scale=0.95, hair="long", happy=True, pose="run")
    d.text((x0 + 150, y0 + 22), "7:00 AM", fill=0, font=FONT_SMALL, anchor="ma")


def art_6(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Kolacja po 20:00 - śródziemnomorskie przysmaki."""
    # Clock showing 20:15
    cx, cy = x0 + 70, y0 + 62
    d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=255, outline=0, width=3)
    d.line([(cx, cy), (cx - 14, cy - 10)], fill=0, width=3)
    d.line([(cx, cy), (cx + 18, cy + 8)], fill=0, width=2)
    d.text((cx, cy + 40), "20:15!", fill=0, font=FONT_BADGE, anchor="ma")

    # Table + big plate of paella/tapas
    ty = y0 + h - 42
    d.line([(x0 + 128, ty), (x0 + w - 22, ty)], fill=0, width=3)
    d.line([(x0 + 150, ty), (x0 + 150, ty + 28)], fill=0, width=3)
    d.line([(x0 + w - 44, ty), (x0 + w - 44, ty + 28)], fill=0, width=3)
    # Plate
    d.arc([x0 + 166, ty - 26, x0 + 296, ty + 8], 0, 180, fill=0, width=3)
    d.line([(x0 + 162, ty - 10), (x0 + 300, ty - 10)], fill=0, width=3)
    # Food details + steam
    for fx in (192, 224, 256):
        d.ellipse([x0 + fx, ty - 22, x0 + fx + 14, ty - 12], outline=0, width=2)
        d.arc([x0 + fx + 2, ty - 52, x0 + fx + 12, ty - 30], 90, 270, fill=0, width=2)
    # Wine/juice glass
    d.polygon([(x0 + 314, ty - 36), (x0 + 334, ty - 36), (x0 + 324, ty - 18)], outline=0, width=2)
    d.line([(x0 + 324, ty - 18), (x0 + 324, ty)], fill=0, width=2)
    d.line([(x0 + 316, ty), (x0 + 332, ty)], fill=0, width=2)


def art_7(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Zakupy pyszności dzień przed powrotem."""
    # Klaudia carrying bags
    draw_person(d, x0 + 120, y0 + 76, scale=0.95, hair="long", happy=True)
    # Bag 1
    d.rectangle([x0 + 62, y0 + 104, x0 + 100, y0 + 152], fill=255, outline=0, width=3)
    d.arc([x0 + 70, y0 + 92, x0 + 92, y0 + 114], 180, 360, fill=0, width=2)
    # Bag 2
    d.rectangle([x0 + 142, y0 + 100, x0 + 184, y0 + 152], fill=255, outline=0, width=3)
    d.arc([x0 + 152, y0 + 88, x0 + 174, y0 + 110], 180, 360, fill=0, width=2)
    # Goodies icons on right: croissant, cheese/jamon, olives
    d.rounded_rectangle([x0 + 216, y0 + 26, x0 + 340, y0 + 146], radius=10, fill=255, outline=0, width=2)
    d.text((x0 + 278, y0 + 38), "PYSZNOSCI:", fill=0, font=FONT_SMALL, anchor="ma")
    d.text((x0 + 278, y0 + 66), "* Oliwki", fill=0, font=FONT_CAP, anchor="ma")
    d.text((x0 + 278, y0 + 90), "* Sery", fill=0, font=FONT_CAP, anchor="ma")
    d.text((x0 + 278, y0 + 114), "* Slodkosci", fill=0, font=FONT_CAP, anchor="ma")


def art_8(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Juliusz przy biurku: pracuje (nie)ciężko i tęskni."""
    # Desk
    dy = y0 + h - 44
    d.line([(x0 + 40, dy), (x0 + 240, dy)], fill=0, width=3)
    # Laptop
    d.polygon([(x0 + 130, dy), (x0 + 185, dy), (x0 + 195, dy - 34), (x0 + 140, dy - 34)], fill=255, outline=0, width=3)
    # Juliusz sitting
    draw_person(d, x0 + 92, y0 + 78, scale=0.9, hair="short", happy=False, pose="sit")
    # Thought bubble with heart
    d.ellipse([x0 + 220, y0 + 24, x0 + 324, y0 + 96], fill=255, outline=0, width=2)
    d.ellipse([x0 + 186, y0 + 72, x0 + 196, y0 + 82], fill=255, outline=0, width=2)
    d.ellipse([x0 + 202, y0 + 60, x0 + 214, y0 + 72], fill=255, outline=0, width=2)
    draw_heart(d, x0 + 272, y0 + 58, size=18, filled=True)


def art_9(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Juliusz na lotnisku z tabliczką 'KLAUDIA'."""
    draw_person(d, x0 + 110, y0 + 78, scale=0.95, hair="short", happy=True)
    # Big sign held up
    d.rectangle([x0 + 162, y0 + 48, x0 + 332, y0 + 114], fill=255, outline=0, width=3)
    d.text((x0 + 247, y0 + 68), "KLAUDIA", fill=0, font=FONT_TITLE, anchor="ma")
    d.line([(x0 + 128, y0 + 104), (x0 + 162, y0 + 82)], fill=0, width=3)
    d.text((x0 + 247, y0 + 18), "LOTNISKO", fill=0, font=FONT_SMALL, anchor="ma")


def art_10(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int):
    """Powrót razem: autko / serce / domek."""
    ry = y0 + h - 22
    d.line([(x0 + 14, ry), (x0 + w - 14, ry)], fill=0, width=2)
    # Car
    cx, cy = x0 + 60, ry - 48
    d.rounded_rectangle([cx, cy + 16, cx + 140, ry - 8], radius=8, fill=255, outline=0, width=3)
    d.polygon([(cx + 24, cy + 16), (cx + 46, cy - 10), (cx + 102, cy - 10), (cx + 120, cy + 16)], fill=255, outline=0, width=3)
    for wx in (cx + 32, cx + 108):
        d.ellipse([wx - 12, ry - 18, wx + 12, ry + 4], fill=255, outline=0, width=3)
    # Speed lines
    d.line([(x0 + 18, ry - 32), (x0 + 50, ry - 32)], fill=0, width=2)
    d.line([(x0 + 26, ry - 22), (x0 + 48, ry - 22)], fill=0, width=2)
    # Heart above car
    draw_heart(d, cx + 72, cy - 30, size=14, filled=True)
    # Home on right
    hx, hy = x0 + 250, ry - 68
    d.rectangle([hx, hy + 24, hx + 80, ry], fill=255, outline=0, width=3)
    d.polygon([(hx - 8, hy + 24), (hx + 40, hy - 14), (hx + 88, hy + 24)], fill=255, outline=0, width=3)
    d.rectangle([hx + 30, hy + 42, hx + 50, ry], fill=255, outline=0, width=2)


FRAMES = [
    ("1. Klaudia ciężko się uczyła i dojeżdżała spod Olsztyna busami \"Okejkami\" do szkoły, żeby uczyć się jeszcze więcej!", art_1),
    ("2. Klaudia lubiła też pływać na windsurfingu na jeziorze Roś, więc nie tylko nauka była dla niej ważna!", art_2),
    ("3. Prócz tego: tenis, malarstwo, teatr, fizyka, jazda na wrotkach i granie w rollerderby.", art_3),
    ("4. Pewnego dnia wyjechała w delegację z pracy — do Barcelony, by zapoznawać się z innymi naukowcami.", art_4),
    ("5. Rankami biegała brzegiem morza, podziwiając widoki — średnie dla barceloniarzy, wybitne dla Warszawianki!", art_5),
    ("6. Wieczorami zajadała się śródziemnomorskimi przysmakami. Nawet po godz. 20!", art_6),
    ("7. Dzień przed powrotem nakupowała różnych pyszności.", art_7),
    ("8. Cały ten czas Juliusz na nią czekał, pracując nie(ciężko), ale tęskniąc ciężko!", art_8),
    ("9. Dziś Juliusz jedzie z napisem \"Klaudia\" czekać na nią na lotnisku i zawieźć do domu :)", art_9),
    ("10. Wrócili razem szybko i szczęśliwie.", art_10),
]


def build_comic() -> Image.Image:
    art_h = 185
    header_h = 90
    footer_h = 70

    # Measure each frame height based on wrapped caption lines
    frame_blocks = []
    total_h = header_h
    for idx, (text, art_fn) in enumerate(FRAMES, start=1):
        wrapped = textwrap.wrap(text, width=36)
        cap_h = len(wrapped) * 22 + 16
        fh = art_h + cap_h + 10
        frame_blocks.append((idx, wrapped, art_fn, fh))
        total_h += fh + GAP

    total_h += footer_h
    img = Image.new("L", (WIDTH, total_h), 255)
    d = ImageDraw.Draw(img)

    # Header
    d.rectangle([MARGIN, 6, WIDTH - MARGIN, header_h - 8], outline=0, width=3)
    d.text((WIDTH // 2, 22), "KLAUDIA & JULIUSZ", fill=0, font=FONT_TITLE, anchor="ma")
    d.text((WIDTH // 2, 52), "Komiks na rolce termicznej", fill=0, font=FONT_CAP, anchor="ma")

    y = header_h
    for idx, wrapped, art_fn, fh in frame_blocks:
        x0 = MARGIN
        d.rectangle([x0, y, x0 + INNER_W, y + fh], fill=255, outline=0, width=3)
        # Panel number badge
        d.rectangle([x0, y, x0 + 36, y + 24], fill=0)
        d.text((x0 + 18, y + 4), str(idx), fill=255, font=FONT_BADGE, anchor="ma")

        # Draw art
        art_fn(d, x0, y + 4, INNER_W, art_h)

        # Divider between art and caption
        cap_y0 = y + art_h + 4
        d.line([(x0 + 10, cap_y0), (x0 + INNER_W - 10, cap_y0)], fill=0, width=1)

        ty = cap_y0 + 8
        for line in wrapped:
            d.text((WIDTH // 2, ty), line, fill=0, font=FONT_CAP, anchor="ma")
            ty += 22

        y += fh + GAP

    # Footer
    d.text((WIDTH // 2, y + 14), "~ KONIEC ~", fill=0, font=FONT_TITLE, anchor="ma")
    draw_heart(d, WIDTH // 2, y + 48, size=12, filled=True)

    return img.convert("1", dither=Image.Dither.NONE)


def main() -> None:
    out_path = Path(__file__).parent / "comic_klaudia.png"
    comic = build_comic()
    comic.save(out_path)
    cm = comic.height / 8.0 / 10.0  # 203 dpi = 8 dots/mm
    print(f"Saved {out_path} ({comic.width}x{comic.height} px, ~{cm:.1f} cm at 203 DPI)")


if __name__ == "__main__":
    main()
