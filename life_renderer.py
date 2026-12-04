"""Life timeline visualization with dynamic height, tree/galaxy variants, ranges, and adaptive contrast."""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta
from typing import Any

from PIL import Image, ImageDraw

from printer import DEFAULT_WIDTH, atkinson_dither, load_font
from supplement_renderer import _draw_dashed_rect, _wrap_text

LIFE_EXPECTANCY: dict[str, tuple[float, float]] = {
    "Polska": (81.8, 74.4),
    "Japonia": (87.1, 81.1),
    "Szwajcaria": (85.6, 81.6),
    "Hiszpania": (86.1, 80.6),
    "Włochy": (85.4, 81.1),
    "Francja": (85.7, 79.6),
    "Niemcy": (83.2, 78.5),
    "Wielka Brytania": (82.8, 78.8),
    "Norwegia": (84.7, 81.3),
    "Szwecja": (84.9, 81.4),
    "Czechy": (82.1, 76.1),
    "Słowacja": (80.5, 73.7),
    "USA": (80.2, 74.8),
    "Kanada": (83.9, 79.5),
    "Australia": (85.3, 81.3),
    "Korea Południowa": (86.6, 80.6),
    "Chiny": (80.9, 75.5),
    "Brazylia": (79.0, 72.8),
    "Indie": (72.2, 69.2),
    "Ukraina": (77.8, 67.9),
    "Świat (średnia)": (75.6, 70.5),
}


def get_countries() -> list[dict[str, Any]]:
    """Return supported countries with female/male life expectancy."""
    return [{"name": k, "female": v[0], "male": v[1]} for k, v in LIFE_EXPECTANCY.items()]


def get_expected_lifespan(country: str, sex: str) -> float:
    female, male = LIFE_EXPECTANCY.get(country, LIFE_EXPECTANCY["Polska"])
    if sex == "F":
        return female
    if sex == "M":
        return male
    return round((female + male) / 2.0, 1)


def _parse_date(val: str, fallback: date) -> date:
    s = " ".join(val.strip().split())
    for fmt in ("%d %m %Y", "%d%m%Y", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return fallback


def _parse_event_point(val: str, birth: date, fallback: date) -> tuple[date, bool]:
    """Parse DD MM YYYY / DDMMYYYY OR age in years (e.g. '65', '65 lat')."""
    s = val.strip()
    age_str = s.lower().replace("lat", "").replace("lata", "").replace("rok", "").strip()
    try:
        if len(age_str) <= 5 and ("." in age_str or age_str.isdigit()) and len(age_str.replace(".", "")) <= 3:
            yrs = float(age_str)
            whole_y = int(yrs)
            extra_days = round((yrs - whole_y) * 365.2425)
            try:
                target = birth.replace(year=birth.year + whole_y)
            except ValueError:
                target = birth.replace(year=birth.year + whole_y, day=28)
            return target + timedelta(days=extra_days), True
    except ValueError:
        pass
    return _parse_date(s, fallback), False


def _draw_spiral_galaxy(
    gray: Image.Image,
    y_start: int,
    height: int,
    seed: int = 42,
    fade_edge: str = "top",
) -> None:
    """Render a procedural tilted spiral galaxy with starfield directly onto `gray`."""
    w = gray.width
    cx = w / 2.0
    cy = y_start + height * (0.55 if fade_edge == "top" else 0.45)
    px = gray.load()
    rng = random.Random(seed)

    # Background stars with smooth fade near the timeline boundary
    for _ in range(240):
        sx = rng.randint(2, w - 3)
        sy = rng.randint(y_start + 3, y_start + height - 3)
        dist_edge = (sy - y_start) if fade_edge == "top" else (y_start + height - 1 - sy)
        fade = min(1.0, dist_edge / 50.0)
        brightness = int(rng.randint(130, 255) * fade)
        px[sx, sy] = max(px[sx, sy], brightness)
        if brightness > 215 and sx + 1 < w and sy + 1 < y_start + height:
            px[sx + 1, sy] = max(px[sx + 1, sy], brightness - 45)
            px[sx, sy + 1] = max(px[sx, sy + 1], brightness - 45)

    tilt = 0.52
    rot_ang = -0.35
    cos_a = math.cos(rot_ang)
    sin_a = math.sin(rot_ang)
    max_r = w * 0.45

    for y in range(y_start, y_start + height):
        dy_raw = y - cy
        dist_edge = (y - y_start) if fade_edge == "top" else (y_start + height - 1 - y)
        edge_fade = min(1.0, dist_edge / 65.0)
        for x in range(w):
            dx_raw = x - cx
            gx = dx_raw * cos_a - dy_raw * sin_a
            gy = (dx_raw * sin_a + dy_raw * cos_a) / tilt
            r = math.hypot(gx, gy)
            if r > max_r * 1.15:
                continue

            theta = math.atan2(gy, gx)
            core = math.exp(-(r / 21.0) ** 1.6) * 255.0
            arm_twist = 0.115 * r
            arm_phase = math.cos(2.0 * (theta - arm_twist))
            arm_val = max(0.0, arm_phase) ** 2.4
            radial_env = math.exp(-r / 74.0) * (1.0 - math.exp(-r / 9.0))
            halo = math.exp(-r / 58.0) * 68.0
            clump = 0.82 + 0.18 * math.sin(gx * 0.27 + gy * 0.19)
            lum = (core + arm_val * radial_env * 220.0 * clump + halo) * edge_fade
            if lum > 3.0:
                px[x, y] = min(255, max(px[x, y], int(lum)))


def _draw_tree_graphic(gray: Image.Image, y_start: int, height: int, seed: int = 7) -> None:
    """Render a bold, unmistakable procedural tree silhouette & canopy on light background."""
    draw = ImageDraw.Draw(gray)
    w = gray.width
    cx = w // 2
    base_y = y_start + height - 10
    rng = random.Random(seed)

    # Gentle ground hill & roots
    draw.arc([30, base_y - 12, w - 30, base_y + 24], start=180, end=360, fill=40, width=3)
    draw.line([(cx, base_y - 10), (cx - 26, base_y + 2)], fill=15, width=4)
    draw.line([(cx, base_y - 10), (cx + 26, base_y + 2)], fill=15, width=4)

    def branch(x: float, y: float, length: float, angle: float, thickness: float, depth: int) -> None:
        if depth <= 0 or length < 5:
            r = rng.randint(9, 16)
            shade = rng.randint(35, 130)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=shade, outline=20)
            return
        nx = x + length * math.cos(angle)
        ny = y + length * math.sin(angle)
        draw.line([(x, y), (nx, ny)], fill=10, width=max(2, round(thickness)))
        if depth <= 2:
            r = rng.randint(7, 13)
            draw.ellipse([nx - r, ny - r, nx + r, ny + r], fill=rng.randint(50, 140))
        branch(nx, ny, length * 0.74, angle - 0.44 + rng.uniform(-0.08, 0.08), thickness * 0.72, depth - 1)
        branch(nx, ny, length * 0.74, angle + 0.44 + rng.uniform(-0.08, 0.08), thickness * 0.72, depth - 1)
        if depth >= 3:
            branch(nx, ny, length * 0.65, angle + rng.uniform(-0.15, 0.15), thickness * 0.65, depth - 2)

    branch(cx, base_y, height * 0.34, -math.pi / 2.0, 13.0, 5)


def _compute_dynamic_timeline_height(
    event_ages: list[float],
    expected_years: float,
    item_count: int,
) -> int:
    """Scale timeline height smoothly both up and down with event count and clusters."""
    base_h = 500 + item_count * 48
    if len(event_ages) < 2:
        return max(520, base_h)

    sorted_ages = sorted(event_ages)
    dense_pairs = sum(
        1 for i in range(len(sorted_ages) - 1) if (sorted_ages[i + 1] - sorted_ages[i]) < 2.5
    )
    cluster_bonus = min(700, dense_pairs * 55)
    return max(520, min(3200, base_h + cluster_bonus))


def render_life_image(data: dict[str, Any], width: int = DEFAULT_WIDTH) -> Image.Image:
    """Render the life timeline with dynamic height, smooth gradient, and tree/galaxy variants."""
    name = (data.get("name") or "Twoje życie").strip()
    country = (data.get("country") or "Polska").strip()
    sex = (data.get("sex") or "M").strip()
    variant = (data.get("variant") or "tree_to_galaxy").strip()
    is_reversed = variant == "galaxy_to_tree"

    today = date.today()
    birth = _parse_date(str(data.get("birth_date") or "15 05 1995"), date(1995, 5, 15))
    expected_years = get_expected_lifespan(country, sex)

    age_years = max(0.0, (today - birth).days / 365.2425)
    pct_lived = min(100.0, (age_years / expected_years) * 100.0)

    # Pre-parse ages for dynamic height calculation
    all_ages: list[float] = [age_years]
    raw_events = data.get("events", [])
    raw_ranges = data.get("ranges", [])
    for ev in raw_events:
        if (ev.get("title") or "").strip():
            d, _ = _parse_event_point(str(ev.get("date") or ""), birth, birth)
            all_ages.append(max(0.0, min(expected_years, (d - birth).days / 365.2425)))
    for rg in raw_ranges:
        if (rg.get("title") or "").strip():
            sd = _parse_date(str(rg.get("start_date") or ""), birth)
            ed = today if rg.get("ongoing") else _parse_date(str(rg.get("end_date") or ""), today)
            s_a = max(0.0, min(expected_years, (sd - birth).days / 365.2425))
            e_a = max(0.0, min(expected_years, (ed - birth).days / 365.2425))
            all_ages.append((s_a + e_a) / 2.0)

    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 20)
    font_sub = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)
    font_bold = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)
    font_small = load_font(["arial.ttf", "DejaVuSans.ttf"], 12)
    font_age = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 14)

    header_h = 84
    top_spacer = 80  # ~2 cm separation between title badge and top artwork
    art_y0 = header_h + top_spacer
    top_art_h = 240 if is_reversed else 200
    bottom_art_h = 200 if is_reversed else 240
    timeline_h = _compute_dynamic_timeline_height(all_ages, expected_years, len(all_ages))

    tl_y0 = art_y0 + top_art_h
    tl_y1 = tl_y0 + timeline_h
    total_h = tl_y1 + bottom_art_h

    gray = Image.new("L", (width, total_h), 255)
    draw_gray = ImageDraw.Draw(gray)

    # 1. Top artwork + smooth gradient (reaching 90% black = gray 26 at galaxy boundary)
    if not is_reversed:
        # Variant A: Tree (light) -> smooth darkening to 90% black (26) -> Galaxy (0)
        _draw_tree_graphic(gray, art_y0, top_art_h, seed=abs(hash(name)) % 1000)
        for dy in range(timeline_h):
            t = dy / max(1, timeline_h - 1)
            bg_val = max(26, min(255, round(255.0 - (255.0 - 26.0) * (t ** 1.1))))
            draw_gray.line([(0, tl_y0 + dy), (width - 1, tl_y0 + dy)], fill=bg_val)
        # Smooth 40px transition from 90% black (26) to 100% black (0) at galaxy start
        for dy in range(bottom_art_h):
            val = max(0, round(26.0 * max(0.0, 1.0 - dy / 40.0)))
            draw_gray.line([(0, tl_y1 + dy), (width - 1, tl_y1 + dy)], fill=val)
        _draw_spiral_galaxy(gray, tl_y1 - 35, bottom_art_h + 35, seed=abs(hash(name)) % 10000, fade_edge="top")
    else:
        # Variant B: Galaxy (0) -> 90% black (26) at tl_y0 -> smooth lightening to white (255) -> Tree
        # Soft 40px fade from white spacer into black space at art_y0
        for dy in range(40):
            val = max(0, round(255.0 * (1.0 - dy / 39.0)))
            draw_gray.line([(0, art_y0 - 40 + dy), (width - 1, art_y0 - 40 + dy)], fill=val)
        draw_gray.rectangle([0, art_y0, width - 1, tl_y0 - 1], fill=0)
        for dy in range(40):
            y_pos = tl_y0 - 40 + dy
            if y_pos >= art_y0:
                val = round(26.0 * (dy / 39.0))
                draw_gray.line([(0, y_pos), (width - 1, y_pos)], fill=val)
        _draw_spiral_galaxy(gray, art_y0, top_art_h + 35, seed=abs(hash(name)) % 10000, fade_edge="bottom")
        for dy in range(timeline_h):
            t = dy / max(1, timeline_h - 1)
            bg_val = max(26, min(255, round(26.0 + (255.0 - 26.0) * (t ** 1.1))))
            draw_gray.line([(0, tl_y0 + dy), (width - 1, tl_y0 + dy)], fill=bg_val)
        _draw_tree_graphic(gray, tl_y1, bottom_art_h, seed=abs(hash(name)) % 1000)

    # 2. Dither entire grayscale canvas
    bw = atkinson_dither(gray)
    draw = ImageDraw.Draw(bw)

    # 3. Crisp 1-bit Header
    draw.rectangle([0, 0, width - 1, header_h - 1], fill=1)
    draw.rectangle([6, 6, width - 7, header_h - 8], outline=0, width=2)
    draw.text((width // 2, 14), f"{name.upper()} — LINIA ŻYCIA", fill=0, font=font_title, anchor="ma")
    sex_lbl = "K" if sex == "F" else ("M" if sex == "M" else "—")
    draw.text((width // 2, 42), f"Ur.: {birth.strftime('%d %m %Y')} • {country} ({sex_lbl})", fill=0, font=font_sub, anchor="ma")
    draw.text((width // 2, 60), f"Oczekiwana długość życia: {expected_years:.1f} lat", fill=0, font=font_bold, anchor="ma")

    def is_dark_at(t_pos: float) -> bool:
        return (t_pos < 0.48) if is_reversed else (t_pos > 0.52)

    # 4. Timeline axis & high-contrast decade badges (left of axis_x=46, never overlapping events/TERAZ)
    axis_x = 46
    for dy in range(timeline_h):
        t = dy / max(1, timeline_h - 1)
        fg = 1 if is_dark_at(t) else 0
        bw.putpixel((axis_x, tl_y0 + dy), fg)
        bw.putpixel((axis_x + 1, tl_y0 + dy), fg)

    max_decade = int(expected_years // 10) * 10
    for yr in range(0, max_decade + 1, 10):
        t = yr / expected_years
        y = tl_y0 + round(t * (timeline_h - 1))
        fg = 1 if is_dark_at(t) else 0
        draw.line([(axis_x - 7, y), (axis_x + 7, y)], fill=fg, width=2)
        yr_str = str(yr)
        # Crisp white badge with black border so age numbers always stand out clearly
        draw.rectangle([4, y - 10, 36, y + 10], fill=1, outline=0, width=2)
        draw.text((20, y), yr_str, fill=0, font=font_age, anchor="mm")

    # 5. Current moment ("TERAZ") — reserve its vertical band so callouts never cover it
    now_t = min(1.0, age_years / expected_years)
    now_y = tl_y0 + round(now_t * (timeline_h - 1))
    now_dark = is_dark_at(now_t)
    now_fg = 1 if now_dark else 0
    now_text = f"TERAZ • {age_years:.1f} lat ({pct_lived:.0f}%)"
    tb = draw.textbbox((0, 0), now_text, font=font_bold)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    now_bx1 = width - 10
    now_bx0 = now_bx1 - tw - 14
    now_by0 = max(tl_y0 + 4, now_y - th - 10)
    now_by1 = now_by0 + th + 8

    # 6. Duration Ranges (adaptive-contrast brackets)
    parsed_ranges: list[tuple[int, int, str, str]] = []
    for rg in raw_ranges:
        rg_title = (rg.get("title") or "").strip()
        if not rg_title:
            continue
        s_date = _parse_date(str(rg.get("start_date") or ""), birth)
        ongoing = bool(rg.get("ongoing"))
        e_date = today if ongoing else _parse_date(str(rg.get("end_date") or ""), today)
        if e_date < s_date:
            s_date, e_date = e_date, s_date
        s_age = max(0.0, min(expected_years, (s_date - birth).days / 365.2425))
        e_age = max(0.0, min(expected_years, (e_date - birth).days / 365.2425))
        y0 = tl_y0 + round((s_age / expected_years) * (timeline_h - 1))
        y1 = max(y0 + 6, tl_y0 + round((e_age / expected_years) * (timeline_h - 1)))
        span_lbl = f"{s_date.strftime('%Y')}–{'teraz' if ongoing else e_date.strftime('%Y')}"
        parsed_ranges.append((y0, y1, span_lbl, rg_title))

    parsed_ranges.sort(key=lambda item: item[0])

    lane_ends = [-1, -1, -1]
    range_callouts: list[tuple[int, int, str, str]] = []
    for y0, y1, span_lbl, rg_title in parsed_ranges:
        lane = 0
        for idx, le in enumerate(lane_ends):
            if y0 > le + 4:
                lane = idx
                break
        else:
            lane = lane_ends.index(min(lane_ends))
        lane_ends[lane] = y1
        bx = 53 + lane * 7

        for py in range(y0, y1 + 1):
            t_local = (py - tl_y0) / max(1, timeline_h - 1)
            fg = 1 if is_dark_at(t_local) else 0
            halo = 0 if fg == 1 else 1
            for hx in (bx - 1, bx + 2):
                if 0 <= hx < width:
                    bw.putpixel((hx, py), halo)
            bw.putpixel((bx, py), fg)
            bw.putpixel((bx + 1, py), fg)

        for cap_y in (y0, y1):
            t_cap = (cap_y - tl_y0) / max(1, timeline_h - 1)
            fg_cap = 1 if is_dark_at(t_cap) else 0
            draw.line([(axis_x + 3, cap_y), (bx + 1, cap_y)], fill=fg_cap, width=2)

        mid_y = (y0 + y1) // 2
        range_callouts.append((mid_y, bx + 2, span_lbl, rg_title))

    # 7. Merge Point Events & Range Callouts
    callouts: list[tuple[int, int, str, str, bool, bool, bool]] = []
    for mid_y, anchor_x, span_lbl, rg_title in range_callouts:
        callouts.append((mid_y, anchor_x, span_lbl, rg_title, True, False, False))

    for ev in raw_events:
        ev_title = (ev.get("title") or "").strip()
        if not ev_title:
            continue
        ev_date, _ = _parse_event_point(str(ev.get("date") or ""), birth, birth)
        ev_age = max(0.0, min(expected_years, (ev_date - birth).days / 365.2425))
        ev_y = tl_y0 + round((ev_age / expected_years) * (timeline_h - 1))
        is_future = ev_date > today
        is_birth = bool(ev.get("is_birth"))
        callouts.append((ev_y, axis_x, ev_date.strftime("%Y"), ev_title, False, is_future, is_birth))

    callouts.sort(key=lambda item: item[0])

    last_box_bottom = tl_y0 + 4
    min_gap = 6
    box_left = 78
    box_right = width - 10

    for exact_y, anchor_x, date_lbl, title_txt, is_range, is_future, is_birth in callouts:
        t_ev = (exact_y - tl_y0) / max(1, timeline_h - 1)
        is_dark = is_dark_at(t_ev)
        dot_fg = 1 if is_dark else 0
        if not is_range:
            if is_future:
                draw.ellipse([axis_x - 4, exact_y - 4, axis_x + 4, exact_y + 4], fill=1 if not is_dark else 0, outline=dot_fg, width=2)
            else:
                draw.ellipse([axis_x - 4, exact_y - 4, axis_x + 4, exact_y + 4], fill=dot_fg, outline=dot_fg)

        label = f"{date_lbl} (plan): {title_txt}" if is_future else f"{date_lbl}: {title_txt}"
        lines = _wrap_text(draw, label, font_small, box_right - box_left - 14)[:2]
        box_h = len(lines) * 15 + 8
        box_y0 = max(last_box_bottom + min_gap, exact_y - box_h // 2)
        # Never overlap the TERAZ pill/line band
        if not (box_y0 + box_h < now_by0 - 6 or box_y0 > now_y + 6):
            box_y0 = now_y + 8
        if box_y0 + box_h > tl_y1 - 6:
            box_y0 = tl_y1 - 6 - box_h
        box_y1 = box_y0 + box_h
        last_box_bottom = box_y1

        draw.line([(anchor_x, exact_y), (box_left, box_y0 + box_h // 2)], fill=dot_fg, width=1)
        if is_future:
            draw.rectangle([box_left, box_y0, box_right, box_y1], fill=1)
            _draw_dashed_rect(draw, (box_left, box_y0, box_right, box_y1), dash=4, gap=3)
        else:
            draw.rectangle([box_left, box_y0, box_right, box_y1], fill=1, outline=0, width=2)
        if is_range:
            draw.rectangle([box_left, box_y0, box_left + 4, box_y1], fill=0)

        ly = box_y0 + 4
        if is_birth:
            # NARODZINY -> left aligned
            text_x = box_left + (9 if is_range else 6)
            for ln in lines:
                draw.text((text_x, ly), ln, fill=0, font=font_small, anchor="la")
                ly += 15
        else:
            # All other events -> right aligned
            text_x = box_right - 6
            for ln in lines:
                draw.text((text_x, ly), ln, fill=0, font=font_small, anchor="ra")
                ly += 15

    # Draw TERAZ line & pill on top so it is always crisp and unobstructed
    draw.line([(axis_x, now_y), (width - 10, now_y)], fill=now_fg, width=2)
    draw.rectangle([now_bx0, now_by0, now_bx1, now_by1], fill=1 if now_dark else 0, outline=now_fg, width=2)
    draw.text((now_bx0 + 7, now_by0 + 4), now_text, fill=0 if now_dark else 1, font=font_bold)

    return bw
