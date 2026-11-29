"""Generate a 1.5-meter (384x12000 px) subterranean cross-section scroll for FDT4-0."""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from poster_print import DEFAULT_FEED, DEFAULT_PORT, DEFAULT_WIDTH, atkinson_dither

WIDTH = DEFAULT_WIDTH
HEIGHT = 12000  # 1500 mm = 1.5 m at 203 DPI (8 dots/mm)


def load_fonts():
    try:
        title = ImageFont.truetype("arialbd.ttf", 20)
        label = ImageFont.truetype("arialbd.ttf", 14)
        mono = ImageFont.truetype("consola.ttf", 13)
        return title, label, mono
    except OSError:
        d = ImageFont.load_default()
        return d, d, d


FONT_TITLE, FONT_LABEL, FONT_MONO = load_fonts()


def wavy_line(draw: ImageDraw.ImageDraw, y_base: int, amp: float, freq: float, phase: float, width: int = 2, fill: int = 0) -> list[tuple[int, int]]:
    pts = []
    for x in range(0, WIDTH + 4, 4):
        y = int(y_base + amp * math.sin(x * freq + phase) + (amp * 0.4) * math.cos(x * freq * 2.3 - phase))
        pts.append((x, y))
    draw.line(pts, fill=fill, width=width)
    return pts


def fill_band(draw: ImageDraw.ImageDraw, y_top_fn, y_bot_fn, fill_val: int) -> None:
    pts_top = [(x, y_top_fn(x)) for x in range(0, WIDTH + 8, 8)]
    pts_bot = [(x, y_bot_fn(x)) for x in range(WIDTH, -8, -8)]
    draw.polygon(pts_top + pts_bot, fill=fill_val)


def draw_depth_tag(draw: ImageDraw.ImageDraw, y: int, depth_text: str, zone_name: str) -> None:
    draw.line([(0, y), (18, y)], fill=0, width=2)
    box_w = max(72, len(depth_text) * 8 + 14)
    draw.rectangle([4, y + 4, 4 + box_w, y + 24], fill=255, outline=0, width=2)
    draw.text((4 + box_w // 2, y + 7), depth_text, fill=0, font=FONT_MONO, anchor="ma")
    if zone_name:
        zw = len(zone_name) * 9 + 16
        draw.rectangle([WIDTH - zw - 6, y + 4, WIDTH - 6, y + 24], fill=255, outline=0, width=2)
        draw.text((WIDTH - zw // 2 - 6, y + 7), zone_name, fill=0, font=FONT_LABEL, anchor="ma")


def draw_rock_speckles(draw: ImageDraw.ImageDraw, rng: random.Random, y0: int, y1: int, count: int, dark: int = 160) -> None:
    for _ in range(count):
        x = rng.randint(6, WIDTH - 6)
        y = rng.randint(y0, y1)
        r = rng.randint(1, 3)
        if rng.random() < 0.35:
            draw.ellipse([x - r, y - r, x + r, y + r], outline=0, width=1)
        else:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=dark)


def draw_crystal_cluster(draw: ImageDraw.ImageDraw, cx: int, cy: int, angle_deg: float, count: int = 5, scale: float = 1.0) -> None:
    for i in range(count):
        a = math.radians(angle_deg + (i - count // 2) * 22)
        length = int((38 + (i % 2) * 24) * scale)
        w = int((9 + (i % 3) * 3) * scale)
        nx, ny = math.cos(a), math.sin(a)
        px, py = -ny, nx
        tip = (cx + nx * length, cy + ny * length)
        s1 = (cx + nx * (length * 0.72) + px * w, cy + ny * (length * 0.72) + py * w)
        s2 = (cx + nx * (length * 0.72) - px * w, cy + ny * (length * 0.72) - py * w)
        b1 = (cx + px * w * 0.8, cy + py * w * 0.8)
        b2 = (cx - px * w * 0.8, cy - py * w * 0.8)
        draw.polygon([b1, s1, tip, s2, b2], fill=255, outline=0, width=2)
        draw.line([(cx, cy), tip], fill=0, width=1)


def build_subterranean() -> Image.Image:
    rng = random.Random(4242)
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    d = ImageDraw.Draw(img)

    # Background strata shading (subtle grayscale bands before line art)
    strata_defs = [
        (860, 1900, 232),
        (1900, 2900, 222),
        (2900, 4000, 210),
        (4000, 5100, 225),
        (5100, 6200, 200),
        (6200, 7300, 212),
        (7300, 8400, 192),
        (8400, 9500, 208),
        (9500, 10600, 175),
        (10600, 11400, 155),
        (11400, 12000, 130),
    ]
    for y0, y1, shade in strata_defs:
        fill_band(
            d,
            lambda x, yb=y0: int(yb + 14 * math.sin(x * 0.025 + yb * 0.01)),
            lambda x, yb=y1: int(yb + 14 * math.sin(x * 0.025 + yb * 0.01)),
            shade,
        )

    # ==================== 1. SURFACE (0 .. 860) ====================
    # Sky gradient at top
    for y in range(0, 320, 4):
        val = 215 + int(40 * (y / 320))
        d.line([(0, y), (WIDTH, y)], fill=val, width=4)

    d.text((WIDTH // 2, 24), "PODZIEMNY PRZEKROJ", fill=0, font=FONT_TITLE, anchor="ma")
    d.text((WIDTH // 2, 50), "Wyprawa 1.5 metra w glab Ziemi", fill=0, font=FONT_MONO, anchor="ma")

    # Sun & clouds
    d.ellipse([295, 86, 351, 142], fill=255, outline=0, width=3)
    for ang in range(0, 360, 30):
        r = math.radians(ang)
        d.line([(323 + int(34 * math.cos(r)), 114 + int(34 * math.sin(r))),
                (323 + int(44 * math.cos(r)), 114 + int(44 * math.sin(r)))], fill=0, width=2)
    for cx, cy in ((78, 124), (195, 105)):
        d.ellipse([cx - 32, cy - 12, cx + 32, cy + 16], fill=255, outline=0, width=2)
        d.ellipse([cx - 18, cy - 22, cx + 14, cy + 8], fill=255, outline=0, width=2)

    # Rolling hills & grass line
    ground_pts = wavy_line(d, 740, 12, 0.02, 0.4, width=3)
    # House on left hill
    hx, hy = 38, 636
    d.rectangle([hx, hy + 34, hx + 94, 738], fill=255, outline=0, width=3)
    d.polygon([(hx - 10, hy + 34), (hx + 47, hy - 14), (hx + 104, hy + 34)], fill=255, outline=0, width=3)
    d.rectangle([hx + 64, hy - 8, hx + 78, hy + 18], fill=255, outline=0, width=2)  # chimney
    # Smoke puffs
    for sx, sy, sr in ((hx + 72, hy - 26, 7), (hx + 80, hy - 44, 10), (hx + 92, hy - 66, 13)):
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=255, outline=0, width=2)
    d.rectangle([hx + 16, hy + 54, hx + 38, hy + 78], fill=255, outline=0, width=2)
    d.rectangle([hx + 54, hy + 62, hx + 78, 738], fill=255, outline=0, width=2)

    # Pine tree on right
    tx = 326
    d.rectangle([tx - 6, 685, tx + 6, 742], fill=255, outline=0, width=2)
    for ty, tw in ((640, 34), (604, 28), (572, 22)):
        d.polygon([(tx - tw, ty + 48), (tx, ty), (tx + tw, ty + 48)], fill=255, outline=0, width=2)

    # Mine shaft / elevator headframe in center
    shaft_x = 192
    d.rectangle([shaft_x - 24, 650, shaft_x + 24, 742], fill=255, outline=0, width=3)
    d.line([(shaft_x - 24, 650), (shaft_x, 608), (shaft_x + 24, 650)], fill=0, width=3)
    d.ellipse([shaft_x - 10, 616, shaft_x + 10, 636], fill=255, outline=0, width=2)

    # Continuous exploration shaft / drill cable going down!
    d.rectangle([shaft_x - 20, 742, shaft_x + 20, 1880], fill=255, outline=0, width=2)
    # Elevator cage at y=810
    d.rectangle([shaft_x - 15, 790, shaft_x + 15, 835], fill=240, outline=0, width=2)
    d.line([(shaft_x, 636), (shaft_x, 790)], fill=0, width=2)
    draw_depth_tag(d, 748, "0 m", "POWIERZCHNIA")

    # ==================== 2. ROOTS & BURROWS (860 .. 1900) ====================
    wavy_line(d, 860, 14, 0.025, 860 * 0.01, width=2)
    draw_depth_tag(d, 880, "-10 m", "KORZENIE")
    draw_rock_speckles(d, rng, 890, 1880, 180, dark=140)

    # Winding tree roots from pine tree & left
    def draw_root(x0, y0, dx, depth):
        if depth <= 0 or y0 > 1800:
            return
        x1 = max(12, min(WIDTH - 12, x0 + dx + rng.randint(-18, 18)))
        y1 = y0 + rng.randint(48, 85)
        d.line([(x0, y0), (x1, y1)], fill=0, width=max(1, depth))
        draw_root(x1, y1, dx // 2, depth - 1)
        if depth >= 2:
            draw_root(x1, y1, -dx + rng.randint(-20, 20), depth - 2)

    draw_root(326, 744, -22, 4)
    draw_root(28, 880, 24, 3)

    # Badger / mole burrow on left
    d.rounded_rectangle([24, 1180, 156, 1280], radius=24, fill=255, outline=0, width=3)
    d.line([(12, 1140), (54, 1195)], fill=0, width=3)
    # Sleeping little critter inside burrow
    d.ellipse([54, 1226, 116, 1266], fill=230, outline=0, width=2)
    d.ellipse([104, 1222, 134, 1250], fill=245, outline=0, width=2)
    d.text((88, 1196), "Zzz...", fill=0, font=FONT_MONO, anchor="ma")

    # Buried treasure chest on right
    cx, cy = 264, 1520
    d.rectangle([cx, cy + 16, cx + 68, cy + 58], fill=255, outline=0, width=3)
    d.arc([cx, cy - 2, cx + 68, cy + 34], 180, 360, fill=0, width=3)
    d.line([(cx, cy + 16), (cx + 68, cy + 16)], fill=0, width=3)
    d.rectangle([cx + 28, cy + 12, cx + 40, cy + 26], fill=0)

    # ==================== 3. METRO & PIPES (1900 .. 2900) ====================
    wavy_line(d, 1900, 14, 0.025, 1900 * 0.01, width=2)
    draw_depth_tag(d, 1920, "-30 m", "INFRASTRUKTURA")

    # Sewer / water pipes
    for py in (2020, 2110):
        d.rectangle([0, py, WIDTH, py + 28], fill=255, outline=0, width=3)
        for jx in range(44, WIDTH, 90):
            d.rectangle([jx, py - 6, jx + 12, py + 34], fill=240, outline=0, width=2)
    # Valve wheel
    d.line([(290, 2020), (290, 1995)], fill=0, width=3)
    d.ellipse([274, 1982, 306, 1998], fill=255, outline=0, width=3)

    # Metro tunnel & train cross-section!
    ty = 2340
    d.rectangle([16, ty, WIDTH - 16, ty + 230], fill=255, outline=0, width=4)
    d.text((WIDTH // 2, ty + 14), "STACJA METRO: GLEBOKA", fill=0, font=FONT_LABEL, anchor="ma")
    # Metro train car
    d.rounded_rectangle([42, ty + 48, WIDTH - 42, ty + 188], radius=18, fill=245, outline=0, width=3)
    for wx in range(62, WIDTH - 94, 58):
        d.rounded_rectangle([wx, ty + 68, wx + 42, ty + 124], radius=6, fill=255, outline=0, width=2)
    # Wheels & rails
    d.line([(16, ty + 206), (WIDTH - 16, ty + 206)], fill=0, width=4)
    for rx in range(28, WIDTH - 28, 22):
        d.line([(rx, ty + 206), (rx, ty + 216)], fill=0, width=3)

    # Cable bundle descending from metro
    d.line([(86, 2570), (86, 2920)], fill=0, width=3)
    d.line([(94, 2570), (94, 2920)], fill=0, width=2)

    # ==================== 4. FOSSILS & DINOSAUR (2900 .. 4000) ====================
    wavy_line(d, 2900, 14, 0.025, 2900 * 0.01, width=2)
    draw_depth_tag(d, 2920, "-120 m", "SKAMIELINY")
    draw_rock_speckles(d, rng, 2950, 3980, 220, dark=120)

    # Diagonal sedimentary lines
    for sy in range(3000, 3900, 90):
        d.line([(0, sy), (WIDTH, sy + 42)], fill=150, width=1)

    # Ammonite spirals
    for ax, ay, scale in ((76, 3140, 1.0), (310, 3720, 0.85)):
        pts = []
        for t in range(0, 720, 15):
            rad = math.radians(t)
            r = 2 + (t / 720) * 32 * scale
            pts.append((ax + int(r * math.cos(rad)), ay + int(r * math.sin(rad))))
        d.line(pts, fill=0, width=3)

    # T-Rex fossil skeleton embedded in rock!
    fx, fy = 128, 3320
    # Skull
    d.rounded_rectangle([fx + 100, fy, fx + 206, fy + 62], radius=14, fill=255, outline=0, width=3)
    d.ellipse([fx + 124, fy + 14, fx + 148, fy + 34], fill=180, outline=0, width=2)  # eye socket
    # Teeth
    for tx in range(fx + 122, fx + 200, 14):
        d.polygon([(tx, fy + 62), (tx + 6, fy + 76), (tx + 12, fy + 62)], fill=255, outline=0, width=2)
    # Spine & ribs
    spine_pts = [(fx + 100, fy + 40), (fx + 40, fy + 72), (fx - 20, fy + 128), (fx - 70, fy + 190)]
    d.line(spine_pts, fill=0, width=5)
    for i in range(6):
        rx = fx + 80 - i * 20
        ry = fy + 52 + i * 16
        d.arc([rx - 22, ry, rx + 26, ry + 78], 260, 110, fill=0, width=3)
    d.text((WIDTH // 2, 3590), "TYRANOZAUR  (-120 m)", fill=0, font=FONT_MONO, anchor="ma")

    # ==================== 5. FLOODED CAVERNS (4000 .. 5100) ====================
    wavy_line(d, 4000, 14, 0.025, 4000 * 0.01, width=2)
    draw_depth_tag(d, 4020, "-350 m", "JASKINIE")

    # Big cavern cutout
    cav_y0, cav_y1 = 4120, 5020
    d.polygon([(18, cav_y0), (140, cav_y0 - 25), (270, cav_y0 + 10), (WIDTH - 16, cav_y0 - 15),
               (WIDTH - 12, cav_y1), (260, cav_y1 + 20), (110, cav_y1 - 12), (22, cav_y1 + 10)],
              fill=255, outline=0, width=3)

    # Stalactites from ceiling
    for sx in range(36, WIDTH - 30, 34):
        sh = rng.randint(55, 145)
        d.polygon([(sx - 11, cav_y0), (sx, cav_y0 + sh), (sx + 11, cav_y0)], fill=240, outline=0, width=2)

    # Underground lake surface at 4620
    lake_y = 4620
    for wy in range(lake_y, cav_y1 - 10, 26):
        for wx in range(28, WIDTH - 44, 34):
            d.arc([wx, wy - 7, wx + 34, wy + 7], 0, 180, fill=0, width=2)

    # Mini bathyscaphe / submarine exploring the cave!
    bx, by = 186, 4760
    d.ellipse([bx - 52, by - 28, bx + 52, by + 28], fill=255, outline=0, width=3)
    d.rectangle([bx - 16, by - 42, bx + 16, by - 24], fill=255, outline=0, width=2)
    d.ellipse([bx - 14, by - 14, bx + 14, by + 14], fill=210, outline=0, width=2)
    d.line([(bx + 52, by), (bx + 98, by - 18)], fill=0, width=2)  # searchlight beam
    d.line([(bx + 52, by), (bx + 98, by + 18)], fill=0, width=2)

    # ==================== 6. CRYSTAL MINE (5100 .. 6200) ====================
    wavy_line(d, 5100, 14, 0.025, 5100 * 0.01, width=2)
    draw_depth_tag(d, 5120, "-800 m", "KRYSZTALY")
    draw_rock_speckles(d, rng, 5150, 6180, 180, dark=110)

    # Timber mine gallery
    my = 5260
    d.rectangle([30, my, WIDTH - 30, my + 240], fill=255, outline=0, width=3)
    # Wooden support beams
    for bx in (38, 124, 244, WIDTH - 54):
        d.rectangle([bx, my, bx + 16, my + 240], fill=215, outline=0, width=2)
    d.rectangle([30, my, WIDTH - 30, my + 18], fill=215, outline=0, width=2)
    # Minecart
    d.polygon([(145, my + 146), (235, my + 146), (222, my + 206), (158, my + 206)], fill=235, outline=0, width=3)
    for wx in (166, 214):
        d.ellipse([wx - 11, my + 206, wx + 11, my + 228], fill=255, outline=0, width=3)
    d.line([(30, my + 228), (WIDTH - 30, my + 228)], fill=0, width=3)

    # Giant crystal geode chamber below
    d.rounded_rectangle([24, 5620, WIDTH - 24, 6100], radius=32, fill=255, outline=0, width=3)
    draw_crystal_cluster(d, 36, 5880, -35, count=6, scale=1.45)
    draw_crystal_cluster(d, WIDTH - 36, 5940, -145, count=6, scale=1.55)
    draw_crystal_cluster(d, 190, 6095, -90, count=5, scale=1.2)

    # ==================== 7. LOST RUINS (6200 .. 7300) ====================
    wavy_line(d, 6200, 14, 0.025, 6200 * 0.01, width=2)
    draw_depth_tag(d, 6220, "-1500 m", "RUINY")
    draw_rock_speckles(d, rng, 6250, 7280, 160, dark=120)

    ry = 6380
    d.rectangle([28, ry, WIDTH - 28, ry + 540], fill=255, outline=0, width=3)
    # Ancient temple pediment & columns
    d.polygon([(46, ry + 110), (WIDTH // 2, ry + 34), (WIDTH - 46, ry + 110)], fill=235, outline=0, width=3)
    for cx in (68, 134, 242, 308):
        d.rectangle([cx - 12, ry + 110, cx + 12, ry + 480], fill=245, outline=0, width=2)
        d.line([(cx - 4, ry + 118), (cx - 4, ry + 472)], fill=0, width=1)
        d.line([(cx + 4, ry + 118), (cx + 4, ry + 472)], fill=0, width=1)
    # Mysterious monolith with runes in center
    d.polygon([(164, ry + 480), (176, ry + 190), (208, ry + 190), (220, ry + 480)], fill=40, outline=0, width=3)
    for mry in range(ry + 225, ry + 450, 40):
        d.ellipse([184, mry, 200, mry + 16], outline=255, width=2)
        d.line([(192, mry - 6), (192, mry + 22)], fill=255, width=1)
    d.rectangle([38, ry + 480, WIDTH - 38, ry + 516], fill=220, outline=0, width=2)

    # ==================== 8. BIOLUMINESCENT FUNGI (7300 .. 8400) ====================
    wavy_line(d, 7300, 14, 0.025, 7300 * 0.01, width=2)
    draw_depth_tag(d, 7320, "-2800 m", "GRZYBNIA")

    # Dark cavern background for glowing mushrooms
    d.rounded_rectangle([18, 7420, WIDTH - 18, 8300], radius=26, fill=65, outline=0, width=3)
    # Glowing spores
    for _ in range(90):
        sx = rng.randint(30, WIDTH - 30)
        sy = rng.randint(7440, 8280)
        sr = rng.randint(2, 5)
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=255)

    # Giant mushrooms
    for mx, my, mw, mh in ((108, 8260, 74, 240), (262, 8270, 92, 320), (190, 8280, 48, 150)):
        d.rectangle([mx - 12, my - mh, mx + 12, my], fill=235, outline=0, width=3)
        d.chord([mx - mw, my - mh - mw // 2, mx + mw, my - mh + mw // 2], 180, 360, fill=255, outline=0, width=3)
        for spot_dx, spot_dy in ((-mw // 2, -16), (0, -24), (mw // 2, -14)):
            d.ellipse([mx + spot_dx - 8, my - mh + spot_dy - 6, mx + spot_dx + 8, my - mh + spot_dy + 6], fill=180, outline=0, width=1)

    # ==================== 9. SECRET LAB / BUNKER (8400 .. 9500) ====================
    wavy_line(d, 8400, 14, 0.025, 8400 * 0.01, width=2)
    draw_depth_tag(d, 8420, "-4200 m", "SEKTOR 7")

    ly = 8520
    d.rectangle([24, ly, WIDTH - 24, ly + 520], fill=245, outline=0, width=4)
    d.text((WIDTH // 2, ly + 20), "TAJNE LABORATORIUM // SEKTOR 7", fill=0, font=FONT_LABEL, anchor="ma")
    # Vault blast door on left
    d.ellipse([48, ly + 90, 198, ly + 240], fill=220, outline=0, width=4)
    d.ellipse([88, ly + 130, 158, ly + 200], fill=255, outline=0, width=3)
    for ang in range(0, 360, 45):
        r = math.radians(ang)
        d.line([(123, ly + 165), (123 + int(32 * math.cos(r)), ly + 165 + int(32 * math.sin(r)))], fill=0, width=3)

    # Mainframe / CRT terminal on right
    d.rectangle([226, ly + 86, WIDTH - 42, ly + 250], fill=255, outline=0, width=3)
    d.rectangle([242, ly + 102, WIDTH - 58, ly + 178], fill=40, outline=0, width=2)
    d.text((296, ly + 122), "OK>", fill=255, font=FONT_MONO, anchor="ma")
    d.text((296, ly + 144), "TEMP: 98C", fill=255, font=FONT_MONO, anchor="ma")
    # Magnetic tape reels
    d.ellipse([246, ly + 194, 282, ly + 230], fill=230, outline=0, width=2)
    d.ellipse([298, ly + 194, 334, ly + 230], fill=230, outline=0, width=2)

    # Specimen jars at bottom of lab
    for jx in range(60, WIDTH - 60, 76):
        d.rectangle([jx, ly + 330, jx + 44, ly + 440], fill=255, outline=0, width=3)
        d.rectangle([jx + 6, ly + 318, jx + 38, ly + 330], fill=160, outline=0, width=2)
        d.ellipse([jx + 12, ly + 364, jx + 32, ly + 404], fill=190, outline=0, width=2)

    # ==================== 10. BASALT CRUST & MAGMA VEINS (9500 .. 10600) ====================
    wavy_line(d, 9500, 14, 0.025, 9500 * 0.01, width=2)
    draw_depth_tag(d, 9520, "-120 km", "SKORUPA")

    # Cracked basalt veins with bright magma glow inside
    for _ in range(28):
        vx = rng.randint(10, WIDTH - 10)
        vy = rng.randint(9580, 10520)
        pts = [(vx, vy)]
        for _ in range(5):
            vx = max(8, min(WIDTH - 8, vx + rng.randint(-55, 55)))
            vy += rng.randint(25, 65)
            pts.append((vx, vy))
        d.line(pts, fill=0, width=7)
        d.line(pts, fill=245, width=3)

    # ==================== 11. EARTH MANTLE (10600 .. 11400) ====================
    wavy_line(d, 10600, 18, 0.03, 1.2, width=3)
    draw_depth_tag(d, 10620, "-2900 km", "PLASZCZ")

    # Swirling convection plumes (grayscale -> gorgeous Atkinson dither!)
    for y in range(10660, 11400, 4):
        for x in range(0, WIDTH, 4):
            v = math.sin(x * 0.04 + math.sin(y * 0.015) * 2.5) + math.cos(y * 0.025 - x * 0.02)
            shade = int(128 + 110 * (v / 2.0))
            d.rectangle([x, y, x + 3, y + 3], fill=max(20, min(250, shade)))

    # ==================== 12. EARTH'S CORE (11400 .. 12000) ====================
    wavy_line(d, 11400, 16, 0.03, 2.4, width=3)
    draw_depth_tag(d, 11420, "-6371 km", "JADRO ZIEMI")

    core_cx, core_cy = WIDTH // 2, 11730
    # Concentric pressure rings
    for rad, val in ((220, 90), (175, 140), (135, 195), (95, 255)):
        d.ellipse([core_cx - rad, core_cy - rad, core_cx + rad, core_cy + rad], fill=val, outline=0, width=3)
    # Radiant core rays
    for ang in range(0, 360, 15):
        r = math.radians(ang)
        d.line([(core_cx + int(42 * math.cos(r)), core_cy + int(42 * math.sin(r))),
                (core_cx + int(88 * math.cos(r)), core_cy + int(88 * math.sin(r)))], fill=0, width=2)

    d.rounded_rectangle([core_cx - 78, core_cy - 26, core_cx + 78, core_cy + 30], radius=10, fill=255, outline=0, width=2)
    d.text((core_cx, core_cy - 18), "JADRO ZIEMI", fill=0, font=FONT_TITLE, anchor="ma")
    d.text((core_cx, core_cy + 8), "6371 km  |  1.5 m", fill=0, font=FONT_MONO, anchor="ma")

    # Left-side continuous ruler ticks every 200 px (2.5 cm)
    for y in range(800, HEIGHT - 100, 200):
        d.line([(0, y), (10, y)], fill=0, width=2)

    print("Applying Atkinson dithering across 12000 px...")
    return atkinson_dither(img)


def main() -> None:
    out_dir = Path(__file__).parent
    img = build_subterranean()
    out = out_dir / "subterranean_150cm.png"
    img.save(out)
    cm = img.height / 8.0 / 10.0
    print(f"Saved {out} ({img.width}x{img.height} px, ~{cm:.1f} cm at 203 DPI)")


if __name__ == "__main__":
    main()
