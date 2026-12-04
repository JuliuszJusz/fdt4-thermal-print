"""1-bit 384px thermal movie souvenir & chronological keyframe mosaic renderer."""

from __future__ import annotations

import base64
import io
import math
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from printer import DEFAULT_WIDTH, DOTS_PER_MM, atkinson_dither, load_font
from supplement_renderer import _draw_dashed_rect, _wrap_text


def _b64_to_image(data_url: str) -> Image.Image:
    if "," in data_url:
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    raw = base64.b64decode(b64)
    img = Image.open(io.BytesIO(raw))
    return ImageOps.exif_transpose(img)


def _format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _format_axis_time(seconds: float, show_hours: bool) -> str:
    total = max(0, int(round(seconds)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if show_hours:
        return f"{h}:{m:02d}"
    return f"{m}:{s:02d}"


def _enhance_gray(
    img: Image.Image,
    autocontrast: bool = True,
    gamma: float = 1.25,
    sharpen: bool = True,
) -> Image.Image:
    gray = img.convert("L")
    if autocontrast:
        gray = ImageOps.autocontrast(gray, cutoff=1)
    if abs(gamma - 1.0) > 1e-3:
        inv_gamma = 1.0 / max(0.1, gamma)
        lut = [min(255, max(0, round(((i / 255.0) ** inv_gamma) * 255.0))) for i in range(256)]
        gray = gray.point(lut)
    if sharpen:
        gray = gray.filter(ImageFilter.UnsharpMask(radius=1.2, percent=125, threshold=2))
    return gray


def _dither(gray: Image.Image, dither_mode: str) -> Image.Image:
    if dither_mode == "atkinson":
        return atkinson_dither(gray)
    if dither_mode == "floyd":
        return gray.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    return gray.convert("1", dither=Image.Dither.NONE)


def _paste_rotated_text(
    target: Image.Image,
    center_xy: tuple[int, int],
    text: str,
    font: Any,
    fill: int = 0,
    bg: int = 1,
    angle: int = 90,
) -> None:
    """Draw 1-bit text onto a small buffer, rotate it 90/270 deg, and paste centered."""
    scratch = Image.new("1", (1, 1), bg)
    sd = ImageDraw.Draw(scratch)
    tb = sd.textbbox((0, 0), text, font=font)
    tw = max(4, tb[2] - tb[0] + 6)
    th = max(4, tb[3] - tb[1] + 6)
    buf = Image.new("1", (tw, th), bg)
    bd = ImageDraw.Draw(buf)
    bd.text((tw // 2, th // 2), text, fill=fill, font=font, anchor="mm")
    rot = buf.transpose(Image.Transpose.ROTATE_90 if angle == 90 else Image.Transpose.ROTATE_270)
    cx, cy = center_xy
    target.paste(rot, (cx - rot.width // 2, cy - rot.height // 2))


def _draw_ticket_notches(draw: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, max_w: int, max_h: int) -> None:
    """Draw a ticket rectangle with crisp inward corner notches."""
    draw.rectangle([x0, y0, x1, y1], outline=0, width=2)
    for nx, ny in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
        draw.ellipse([nx - 7, ny - 7, nx + 7, ny + 7], fill=1, outline=0, width=2)
    draw.rectangle([0, 0, max_w - 1, y0 - 1], fill=1)
    draw.rectangle([0, y1 + 1, max_w - 1, max_h - 1], fill=1)
    draw.rectangle([0, 0, x0 - 1, max_h - 1], fill=1)
    draw.rectangle([x1 + 1, 0, max_w - 1, max_h - 1], fill=1)


def _compute_vertical_mosaic_layout(
    num_frames: int,
    duration_sec: float,
    aspect_ratio: float,
    cm_per_hour: float,
    cross_count_opt: Any,
    fit_scale: bool,
    gap_px: int,
    show_timeline: bool,
    sprockets: bool,
    flow_direction: str,
    width: int = DEFAULT_WIDTH,
) -> dict[str, Any]:
    aspect = max(0.35, min(3.0, float(aspect_ratio or 16.0 / 9.0)))
    cm_h = max(2.0, min(50.0, float(cm_per_hour or 10.0)))
    gap = max(0, min(6, int(gap_px)))

    sprocket_w = 12 if sprockets else 0
    timeline_left_w = 40 if (show_timeline and flow_direction == "ttb") else 0
    timeline_top_h = 24 if (show_timeline and flow_direction == "ltr") else 0
    pad_x = 4
    grid_x0 = sprocket_w + timeline_left_w + pad_x
    grid_x1 = width - sprocket_w - pad_x
    grid_w = max(80, grid_x1 - grid_x0)

    duration_h = max(float(duration_sec or 0.0) / 3600.0, 1.0 / 60.0)
    target_h_px = max(60, round(duration_h * cm_h * DOTS_PER_MM * 10.0))

    if num_frames <= 0:
        return {
            "empty": True,
            "cols": 0,
            "rows": 0,
            "tw": 0,
            "th": 0,
            "gap": gap,
            "sprocket_w": sprocket_w,
            "timeline_left_w": timeline_left_w,
            "timeline_top_h": timeline_top_h,
            "grid_x0": grid_x0,
            "grid_w": grid_w,
            "mosaic_h": 150,
            "target_h_px": target_h_px,
        }

    opt_str = str(cross_count_opt or "auto").strip().lower()
    if opt_str == "auto":
        best_cols = 7
        best_score = float("inf")
        for c in range(3, 13):
            rows_c = math.ceil(num_frames / c)
            tw_c = max(12, (grid_w - (c - 1) * gap) // c)
            th_c = max(10, round(tw_c / aspect))
            nat_h = rows_c * th_c + max(0, rows_c - 1) * gap
            penalty = 180 if tw_c < 24 else 0
            score = abs(nat_h - target_h_px) + penalty
            if score < best_score:
                best_score = score
                best_cols = c
        cols = best_cols
    else:
        try:
            cols = max(2, min(14, int(opt_str)))
        except ValueError:
            cols = 7

    rows = math.ceil(num_frames / cols)
    tw = max(10, (grid_w - (cols - 1) * gap) // cols)
    used_w = cols * tw + (cols - 1) * gap
    centered_x0 = grid_x0 + max(0, (grid_w - used_w) // 2)

    if fit_scale:
        avail_h = max(rows * 10, target_h_px - timeline_top_h - max(0, rows - 1) * gap)
        th = round(avail_h / rows)
        th = max(max(10, round(tw * 0.35)), min(round(tw * 1.8), th))
    else:
        th = max(10, round(tw / aspect))

    mosaic_h = timeline_top_h + rows * th + max(0, rows - 1) * gap
    return {
        "empty": False,
        "cols": cols,
        "rows": rows,
        "tw": tw,
        "th": th,
        "gap": gap,
        "sprocket_w": sprocket_w,
        "timeline_left_w": timeline_left_w,
        "timeline_top_h": timeline_top_h,
        "grid_x0": centered_x0,
        "grid_w": used_w,
        "mosaic_h": mosaic_h,
        "target_h_px": target_h_px,
    }


def _compute_horizontal_mosaic_layout(
    num_frames: int,
    duration_sec: float,
    aspect_ratio: float,
    cm_per_hour: float,
    cross_count_opt: Any,
    fit_scale: bool,
    gap_px: int,
    show_timeline: bool,
    sprockets: bool,
    flow_direction: str,
    height: int = DEFAULT_WIDTH,
) -> dict[str, Any]:
    aspect = max(0.35, min(3.0, float(aspect_ratio or 16.0 / 9.0)))
    cm_h = max(2.0, min(50.0, float(cm_per_hour or 10.0)))
    gap = max(0, min(6, int(gap_px)))

    sprocket_h = 12 if sprockets else 0
    timeline_top_h = 26 if (show_timeline and flow_direction == "ltr") else 0
    timeline_left_w = 40 if (show_timeline and flow_direction == "ttb") else 0
    pad_y = 4
    grid_y0 = sprocket_h + timeline_top_h + pad_y
    grid_y1 = height - sprocket_h - pad_y
    grid_h = max(80, grid_y1 - grid_y0)

    duration_h = max(float(duration_sec or 0.0) / 3600.0, 1.0 / 60.0)
    target_w_px = max(80, round(duration_h * cm_h * DOTS_PER_MM * 10.0))

    if num_frames <= 0:
        return {
            "empty": True,
            "cols": 0,
            "rows": 0,
            "tw": 0,
            "th": 0,
            "gap": gap,
            "sprocket_h": sprocket_h,
            "timeline_top_h": timeline_top_h,
            "timeline_left_w": timeline_left_w,
            "grid_y0": grid_y0,
            "grid_h": grid_h,
            "mosaic_w": 220,
            "target_w_px": target_w_px,
        }

    opt_str = str(cross_count_opt or "auto").strip().lower()
    if opt_str == "auto":
        best_rows = 10
        best_score = float("inf")
        for r in range(3, 15):
            cols_r = math.ceil(num_frames / r)
            th_r = max(10, (grid_h - (r - 1) * gap) // r)
            tw_r = max(12, round(th_r * aspect))
            nat_w = cols_r * tw_r + max(0, cols_r - 1) * gap
            penalty = 180 if th_r < 18 or tw_r < 24 else 0
            score = abs(nat_w - target_w_px) + penalty
            if score < best_score:
                best_score = score
                best_rows = r
        rows = best_rows
    else:
        try:
            rows = max(2, min(14, int(opt_str)))
        except ValueError:
            rows = 10

    cols = math.ceil(num_frames / rows)
    th = max(10, (grid_h - (rows - 1) * gap) // rows)
    used_h = rows * th + (rows - 1) * gap
    centered_y0 = grid_y0 + max(0, (grid_h - used_h) // 2)

    if fit_scale:
        avail_w = max(cols * 10, target_w_px - timeline_left_w - max(0, cols - 1) * gap)
        tw = round(avail_w / cols)
        tw = max(max(10, round(th * 0.45)), min(round(th * 3.0), tw))
    else:
        tw = max(10, round(th * aspect))

    mosaic_w = timeline_left_w + cols * tw + max(0, cols - 1) * gap + 8
    return {
        "empty": False,
        "cols": cols,
        "rows": rows,
        "tw": tw,
        "th": th,
        "gap": gap,
        "sprocket_h": sprocket_h,
        "timeline_top_h": timeline_top_h,
        "timeline_left_w": timeline_left_w,
        "grid_y0": centered_y0,
        "grid_h": used_h,
        "mosaic_w": mosaic_w,
        "target_w_px": target_w_px,
    }


def _collect_metadata(movie: dict[str, Any], duration_sec: float) -> dict[str, Any]:
    title = str(movie.get("title") or "").strip() or "PAMIĄTKA FILMOWA"
    orig_title = str(movie.get("original_title") or "").strip()
    year = str(movie.get("year") or "").strip()
    director = str(movie.get("director") or "").strip()
    watch_date = str(movie.get("watch_date") or "").strip()
    note = str(movie.get("note") or "").strip()

    meta_rows: list[tuple[str, str]] = []
    if year:
        meta_rows.append(("Rok:", year))
    if director:
        meta_rows.append(("Reż.:", director))
    if duration_sec > 0:
        meta_rows.append(("Czas:", _format_duration(duration_sec)))
    if watch_date:
        meta_rows.append(("Seans:", watch_date))

    return {
        "style": str(movie.get("header_style") or "ticket"),
        "title": title,
        "orig_title": orig_title,
        "meta_rows": meta_rows,
        "note": note,
    }


def _prepare_vertical_header(
    movie: dict[str, Any],
    poster_img: Image.Image | None,
    width: int,
    num_frames: int,
    duration_sec: float,
    cm_per_hour: float,
) -> dict[str, Any]:
    scratch = Image.new("1", (width, 1), 1)
    draw = ImageDraw.Draw(scratch)

    font_banner = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 20)
    font_orig = load_font(["ariali.ttf", "arial.ttf", "DejaVuSans.ttf"], 12)
    font_meta = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)
    font_meta_bold = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)
    font_small = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 11)

    m = _collect_metadata(movie, duration_sec)
    style = m["style"]
    title = m["title"]
    orig_title = m["orig_title"]
    meta_rows = m["meta_rows"]
    note = m["note"]

    poster_box: tuple[int, int, int, int] | None = None

    if style == "ticket":
        y = 10
        banner_h = 26
        y += banner_h + 10
        content_top = y
        pad_x = 14
        if poster_img is not None:
            pw = 112
            ph = max(60, min(185, round(pw * (poster_img.height / max(1, poster_img.width)))))
            poster_box = (pad_x, content_top, pw, ph)
            text_x = pad_x + pw + 10
        else:
            ph = 0
            text_x = pad_x
        text_w = width - pad_x - text_x

        title_lines = _wrap_text(draw, title.upper(), font_title, text_w) or [title.upper()]
        ty = content_top + len(title_lines) * 23

        orig_lines: list[str] = []
        if orig_title and orig_title.lower() != title.lower():
            orig_lines = _wrap_text(draw, f"({orig_title})", font_orig, text_w)
            ty += len(orig_lines) * 15 + 3

        ty += 4
        meta_wrapped: list[tuple[str, list[str]]] = []
        for k, v in meta_rows:
            k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
            vals = _wrap_text(draw, v, font_meta, max(40, text_w - k_w)) or [v]
            meta_wrapped.append((k, vals))
            ty += len(vals) * 16

        note_lines: list[str] = []
        if note:
            ty += 4
            note_lines = _wrap_text(draw, note, font_orig, text_w)
            ty += len(note_lines) * 15

        content_bottom = max(content_top + ph, ty) + 10
        stub_y = content_bottom + 8
        total_header_h = stub_y + 28 + 12
        return {
            "style": style,
            "header_h": total_header_h,
            "banner_h": banner_h,
            "poster_box": poster_box,
            "text_x": text_x,
            "text_w": text_w,
            "content_top": content_top,
            "title_lines": title_lines,
            "orig_lines": orig_lines,
            "meta_wrapped": meta_wrapped,
            "note_lines": note_lines,
            "stub_y": stub_y,
            "fonts": (font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small),
            "stats_text": f"KLATEK: {num_frames}  |  SKALA: {cm_per_hour:.1f} cm/h",
        }

    if style == "poster_top":
        y = 10
        if poster_img is not None:
            pw = width - 24
            ph = max(80, min(480, round(pw * (poster_img.height / max(1, poster_img.width)))))
            poster_box = (12, y, pw, ph)
            y += ph + 10

        text_x = 14
        text_w = width - 28
        title_lines = _wrap_text(draw, title.upper(), font_title, text_w) or [title.upper()]
        bar_top = y
        bar_h = len(title_lines) * 24 + 10
        y += bar_h + 8

        orig_lines = []
        if orig_title and orig_title.lower() != title.lower():
            orig_lines = _wrap_text(draw, orig_title, font_orig, text_w)
            y += len(orig_lines) * 15 + 4

        meta_wrapped = []
        for k, v in meta_rows:
            k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
            vals = _wrap_text(draw, v, font_meta, max(40, text_w - k_w)) or [v]
            meta_wrapped.append((k, vals))
            y += len(vals) * 17

        note_lines = []
        if note:
            y += 4
            note_lines = _wrap_text(draw, note, font_orig, text_w)
            y += len(note_lines) * 15

        y += 8
        return {
            "style": style,
            "header_h": y,
            "bar_top": bar_top,
            "bar_h": bar_h,
            "poster_box": poster_box,
            "text_x": text_x,
            "text_w": text_w,
            "content_top": bar_top + bar_h + 8,
            "title_lines": title_lines,
            "orig_lines": orig_lines,
            "meta_wrapped": meta_wrapped,
            "note_lines": note_lines,
            "fonts": (font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small),
        }

    # "side_by_side"
    y = 10
    pad_x = 10
    if poster_img is not None:
        pw = 132
        ph = max(64, min(215, round(pw * (poster_img.height / max(1, poster_img.width)))))
        poster_box = (pad_x, y, pw, ph)
        text_x = pad_x + pw + 12
    else:
        ph = 0
        text_x = pad_x + 4
    text_w = width - pad_x - text_x

    content_top = y
    title_lines = _wrap_text(draw, title.upper(), font_title, text_w) or [title.upper()]
    ty = content_top + len(title_lines) * 23

    orig_lines = []
    if orig_title and orig_title.lower() != title.lower():
        orig_lines = _wrap_text(draw, orig_title, font_orig, text_w)
        ty += len(orig_lines) * 15 + 3

    ty += 4
    meta_wrapped = []
    for k, v in meta_rows:
        k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
        vals = _wrap_text(draw, v, font_meta, max(40, text_w - k_w)) or [v]
        meta_wrapped.append((k, vals))
        ty += len(vals) * 17

    note_lines = []
    if note:
        ty += 4
        note_lines = _wrap_text(draw, note, font_orig, text_w)
        ty += len(note_lines) * 15

    header_h = max(content_top + ph, ty) + 12
    return {
        "style": style,
        "header_h": header_h,
        "poster_box": poster_box,
        "text_x": text_x,
        "text_w": text_w,
        "content_top": content_top,
        "title_lines": title_lines,
        "orig_lines": orig_lines,
        "meta_wrapped": meta_wrapped,
        "note_lines": note_lines,
        "fonts": (font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small),
    }


def _draw_vertical_header_1bit(draw: ImageDraw.ImageDraw, spec: dict[str, Any], width: int) -> None:
    font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small = spec["fonts"]
    style = spec["style"]
    header_h = spec["header_h"]
    poster_box = spec["poster_box"]

    if style == "ticket":
        _draw_ticket_notches(draw, 4, 4, width - 5, header_h - 5, width, header_h)
        bh = spec["banner_h"]
        draw.rectangle([12, 10, width - 13, 10 + bh], fill=0)
        draw.text((width // 2, 10 + bh // 2), "KINÓWKA • PAMIĄTKA SEANSU", fill=1, font=font_banner, anchor="mm")

        if poster_box is not None:
            px, py, pw, ph = poster_box
            draw.rectangle([px - 1, py - 1, px + pw, py + ph], outline=0, width=1)

        ty = spec["content_top"]
        tx = spec["text_x"]
        for tl in spec["title_lines"]:
            draw.text((tx, ty), tl, fill=0, font=font_title)
            ty += 23
        for ol in spec["orig_lines"]:
            draw.text((tx, ty), ol, fill=0, font=font_orig)
            ty += 15
        if spec["orig_lines"]:
            ty += 3
        ty += 4
        for k, vals in spec["meta_wrapped"]:
            k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
            draw.text((tx, ty), k, fill=0, font=font_meta_bold)
            for idx, vline in enumerate(vals):
                draw.text((tx + (k_w if idx == 0 else 0), ty), vline, fill=0, font=font_meta)
                ty += 16
        if spec["note_lines"]:
            ty += 4
            for nl in spec["note_lines"]:
                draw.text((tx, ty), nl, fill=0, font=font_orig)
                ty += 15

        stub_y = spec["stub_y"]
        for dx in range(12, width - 12, 10):
            draw.line([(dx, stub_y), (min(width - 12, dx + 5), stub_y)], fill=0, width=1)
        draw.text((width // 2, stub_y + 14), spec["stats_text"], fill=0, font=font_small, anchor="mm")
        return

    if style == "poster_top":
        if poster_box is not None:
            px, py, pw, ph = poster_box
            draw.rectangle([px - 1, py - 1, px + pw, py + ph], outline=0, width=2)
        bar_top = spec["bar_top"]
        bar_h = spec["bar_h"]
        draw.rectangle([8, bar_top, width - 9, bar_top + bar_h], fill=0)
        ty = bar_top + 6
        for tl in spec["title_lines"]:
            draw.text((width // 2, ty), tl, fill=1, font=font_title, anchor="ma")
            ty += 24
        y = spec["content_top"]
        tx = spec["text_x"]
        for ol in spec["orig_lines"]:
            draw.text((width // 2, y), ol, fill=0, font=font_orig, anchor="ma")
            y += 15
        if spec["orig_lines"]:
            y += 4
        for k, vals in spec["meta_wrapped"]:
            k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
            draw.text((tx, y), k, fill=0, font=font_meta_bold)
            for idx, vline in enumerate(vals):
                draw.text((tx + (k_w if idx == 0 else 0), y), vline, fill=0, font=font_meta)
                y += 17
        if spec["note_lines"]:
            y += 4
            for nl in spec["note_lines"]:
                draw.text((tx, y), nl, fill=0, font=font_orig)
                y += 15
        draw.line([(8, header_h - 3), (width - 9, header_h - 3)], fill=0, width=2)
        return

    _draw_dashed_rect(draw, (3, 3, width - 4, header_h - 4), dash=6, gap=4)
    if poster_box is not None:
        px, py, pw, ph = poster_box
        draw.rectangle([px - 1, py - 1, px + pw, py + ph], outline=0, width=1)
    ty = spec["content_top"]
    tx = spec["text_x"]
    for tl in spec["title_lines"]:
        draw.text((tx, ty), tl, fill=0, font=font_title)
        ty += 23
    for ol in spec["orig_lines"]:
        draw.text((tx, ty), ol, fill=0, font=font_orig)
        ty += 15
    if spec["orig_lines"]:
        ty += 3
    ty += 4
    for k, vals in spec["meta_wrapped"]:
        k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
        draw.text((tx, ty), k, fill=0, font=font_meta_bold)
        for idx, vline in enumerate(vals):
            draw.text((tx + (k_w if idx == 0 else 0), ty), vline, fill=0, font=font_meta)
            ty += 17
    if spec["note_lines"]:
        ty += 4
        for nl in spec["note_lines"]:
            draw.text((tx, ty), nl, fill=0, font=font_orig)
            ty += 15


def _prepare_horizontal_header(
    movie: dict[str, Any],
    poster_img: Image.Image | None,
    height: int,
    num_frames: int,
    duration_sec: float,
    cm_per_hour: float,
) -> dict[str, Any]:
    """Measure horizontal header block (fits inside height=384 px, grows horizontally)."""
    scratch = Image.new("1", (1, height), 1)
    draw = ImageDraw.Draw(scratch)

    font_banner = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 21)
    font_orig = load_font(["ariali.ttf", "arial.ttf", "DejaVuSans.ttf"], 13)
    font_meta = load_font(["arial.ttf", "DejaVuSans.ttf"], 14)
    font_meta_bold = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 14)
    font_small = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 12)

    m = _collect_metadata(movie, duration_sec)
    style = m["style"]
    title = m["title"]
    orig_title = m["orig_title"]
    meta_rows = m["meta_rows"]
    note = m["note"]

    poster_box: tuple[int, int, int, int] | None = None
    pad_x = 14

    if style == "ticket":
        banner_h = 26
        content_top = 46
        stub_y = height - 40
        avail_h = stub_y - content_top - 8
        if poster_img is not None:
            ph = avail_h
            pw = max(100, min(220, round(ph * (poster_img.width / max(1, poster_img.height)))))
            poster_box = (pad_x, content_top, pw, ph)
            text_x = pad_x + pw + 14
        else:
            text_x = pad_x + 4
        text_w = 240 if poster_img is not None else 290
        header_w = text_x + text_w + pad_x
    elif style == "poster_top":
        content_top = 14
        if poster_img is not None:
            ph = height - 24
            pw = max(120, min(270, round(ph * (poster_img.width / max(1, poster_img.height)))))
            poster_box = (12, 12, pw, ph)
            text_x = 12 + pw + 14
        else:
            text_x = 16
        text_w = 240
        header_w = text_x + text_w + 14
        banner_h = 0
        stub_y = 0
    else:
        content_top = 16
        if poster_img is not None:
            ph = height - 32
            pw = max(110, min(240, round(ph * (poster_img.width / max(1, poster_img.height)))))
            poster_box = (12, 16, pw, ph)
            text_x = 12 + pw + 14
        else:
            text_x = 16
        text_w = 235
        header_w = text_x + text_w + 14
        banner_h = 0
        stub_y = 0

    title_lines = _wrap_text(draw, title.upper(), font_title, text_w) or [title.upper()]
    orig_lines = []
    if orig_title and orig_title.lower() != title.lower():
        orig_lines = _wrap_text(draw, f"({orig_title})", font_orig, text_w)

    meta_wrapped: list[tuple[str, list[str]]] = []
    for k, v in meta_rows:
        k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
        vals = _wrap_text(draw, v, font_meta, max(40, text_w - k_w)) or [v]
        meta_wrapped.append((k, vals))

    note_lines = _wrap_text(draw, note, font_orig, text_w) if note else []

    return {
        "style": style,
        "header_w": header_w,
        "banner_h": banner_h,
        "stub_y": stub_y,
        "poster_box": poster_box,
        "text_x": text_x,
        "text_w": text_w,
        "content_top": content_top,
        "title_lines": title_lines,
        "orig_lines": orig_lines,
        "meta_wrapped": meta_wrapped,
        "note_lines": note_lines,
        "fonts": (font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small),
        "stats_text": f"KLATEK: {num_frames}  |  SKALA: {cm_per_hour:.1f} cm/h",
    }


def _draw_horizontal_header_1bit(draw: ImageDraw.ImageDraw, spec: dict[str, Any], height: int) -> None:
    font_banner, font_title, font_orig, font_meta, font_meta_bold, font_small = spec["fonts"]
    style = spec["style"]
    hw = spec["header_w"]
    poster_box = spec["poster_box"]

    if style == "ticket":
        _draw_ticket_notches(draw, 4, 4, hw - 5, height - 5, hw + 4, height)
        bh = spec["banner_h"]
        draw.rectangle([12, 10, hw - 13, 10 + bh], fill=0)
        draw.text((hw // 2, 10 + bh // 2), "KINÓWKA • PAMIĄTKA SEANSU", fill=1, font=font_banner, anchor="mm")
    elif style == "poster_top":
        draw.rectangle([4, 4, hw - 5, height - 5], outline=0, width=2)
    else:
        _draw_dashed_rect(draw, (4, 4, hw - 5, height - 5), dash=6, gap=4)

    if poster_box is not None:
        px, py, pw, ph = poster_box
        draw.rectangle([px - 1, py - 1, px + pw, py + ph], outline=0, width=1)

    tx = spec["text_x"]
    ty = spec["content_top"]

    if style == "poster_top":
        bar_h = len(spec["title_lines"]) * 25 + 10
        draw.rectangle([tx - 4, ty, hw - 14, ty + bar_h], fill=0)
        bty = ty + 5
        for tl in spec["title_lines"]:
            draw.text((tx + 2, bty), tl, fill=1, font=font_title)
            bty += 25
        ty += bar_h + 8
    else:
        for tl in spec["title_lines"]:
            draw.text((tx, ty), tl, fill=0, font=font_title)
            ty += 24

    for ol in spec["orig_lines"]:
        draw.text((tx, ty), ol, fill=0, font=font_orig)
        ty += 16
    if spec["orig_lines"]:
        ty += 4
    ty += 6
    for k, vals in spec["meta_wrapped"]:
        k_w = draw.textbbox((0, 0), k + " ", font=font_meta_bold)[2]
        draw.text((tx, ty), k, fill=0, font=font_meta_bold)
        for idx, vline in enumerate(vals):
            draw.text((tx + (k_w if idx == 0 else 0), ty), vline, fill=0, font=font_meta)
            ty += 18
    if spec["note_lines"]:
        ty += 6
        for nl in spec["note_lines"]:
            draw.text((tx, ty), nl, fill=0, font=font_orig)
            ty += 16

    if style == "ticket":
        stub_y = spec["stub_y"]
        for dx in range(12, hw - 12, 10):
            draw.line([(dx, stub_y), (min(hw - 12, dx + 5), stub_y)], fill=0, width=1)
        draw.text((hw // 2, stub_y + 14), spec["stats_text"], fill=0, font=font_small, anchor="mm")


def _load_and_prep_frames(
    frames_raw: list[Any],
    frame_rotate: int,
    tw: int,
    th: int,
    autocontrast: bool,
    gamma: float,
    sharpen: bool,
) -> list[Image.Image]:
    out: list[Image.Image] = []
    for frame_entry in frames_raw:
        b64_str = frame_entry.get("data_url") if isinstance(frame_entry, dict) else frame_entry
        if not b64_str:
            continue
        try:
            f_img = _b64_to_image(str(b64_str))
        except Exception:
            continue
        if frame_rotate in (90, 180, 270):
            f_img = f_img.rotate(frame_rotate, expand=True)
        thumb = ImageOps.fit(f_img.convert("L"), (tw, th), method=Image.Resampling.LANCZOS)
        thumb = _enhance_gray(thumb, autocontrast=autocontrast, gamma=gamma, sharpen=sharpen)
        out.append(thumb)
    return out


def _cell_coords(idx: int, rows: int, cols: int, flow_direction: str) -> tuple[int, int]:
    """Return (col, row) for frame `idx` under `ltr` (left->right) or `ttb` (top->bottom)."""
    if flow_direction == "ltr":
        return idx // rows, idx % rows
    return idx % cols, idx // cols


def _render_vertical_movie(
    movie: dict[str, Any],
    poster_img: Image.Image | None,
    width: int,
) -> tuple[Image.Image, dict[str, Any]]:
    frames_raw = movie.get("frames") or []
    num_frames = len(frames_raw)
    duration_sec = float(movie.get("duration_sec") or 0.0)
    frame_rotate = int(movie.get("frame_rotate") or 0)
    raw_aspect = float(movie.get("aspect_ratio") or (16.0 / 9.0))
    effective_aspect = (1.0 / raw_aspect) if frame_rotate in (90, 270) else raw_aspect
    flow_direction = str(movie.get("flow_direction") or "ttb")
    if flow_direction not in ("ltr", "ttb"):
        flow_direction = "ttb"

    cm_per_hour = float(movie.get("cm_per_hour") or 10.0)
    columns_opt = movie.get("columns", "auto")
    fit_scale = bool(movie.get("fit_scale", True))
    gap_px = int(movie.get("gap_px", 2))
    show_timeline = bool(movie.get("show_timeline", True))
    sprockets = bool(movie.get("sprockets", True))
    dither_mode = str(movie.get("dither") or "atkinson")
    gamma = float(movie.get("gamma") or 1.25)
    sharpen = bool(movie.get("sharpen", True))
    autocontrast = bool(movie.get("autocontrast", True))

    header_spec = _prepare_vertical_header(
        movie=movie,
        poster_img=poster_img,
        width=width,
        num_frames=num_frames,
        duration_sec=duration_sec,
        cm_per_hour=cm_per_hour,
    )
    layout = _compute_vertical_mosaic_layout(
        num_frames=num_frames,
        duration_sec=duration_sec,
        aspect_ratio=effective_aspect,
        cm_per_hour=cm_per_hour,
        cross_count_opt=columns_opt,
        fit_scale=fit_scale,
        gap_px=gap_px,
        show_timeline=show_timeline,
        sprockets=sprockets,
        flow_direction=flow_direction,
        width=width,
    )

    header_h = header_spec["header_h"]
    divider_h = 30
    mosaic_y0 = header_h + divider_h
    mosaic_h = layout["mosaic_h"]
    footer_h = 34
    total_h = mosaic_y0 + mosaic_h + footer_h

    gray = Image.new("L", (width, total_h), 255)

    if poster_img is not None and header_spec["poster_box"] is not None:
        px, py, pw, ph = header_spec["poster_box"]
        p_fit = ImageOps.fit(poster_img.convert("L"), (pw, ph), method=Image.Resampling.LANCZOS)
        p_enh = _enhance_gray(p_fit, autocontrast=autocontrast, gamma=gamma, sharpen=sharpen)
        gray.paste(p_enh, (px, py))

    if not layout["empty"]:
        cols = layout["cols"]
        rows = layout["rows"]
        tw = layout["tw"]
        th = layout["th"]
        gap = layout["gap"]
        gx0 = layout["grid_x0"]
        grid_y0 = mosaic_y0 + layout["timeline_top_h"]
        thumbs = _load_and_prep_frames(frames_raw, frame_rotate, tw, th, autocontrast, gamma, sharpen)
        for idx, thumb in enumerate(thumbs):
            c, r = _cell_coords(idx, rows, cols, flow_direction)
            fx = gx0 + c * (tw + gap)
            fy = grid_y0 + r * (th + gap)
            gray.paste(thumb, (fx, fy))

    bw = _dither(gray, dither_mode)
    draw = ImageDraw.Draw(bw)

    _draw_vertical_header_1bit(draw, header_spec, width)

    font_div = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 12)
    font_axis = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 10)
    font_empty = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)

    div_y = header_h + 4
    draw.rectangle([0, div_y, width - 1, div_y + 20], fill=0)
    dur_lbl = _format_duration(duration_sec) if duration_sec > 0 else "—"
    draw.text((width // 2, div_y + 10), f"OŚ CZASU • {dur_lbl} • {num_frames} KLATEK", fill=1, font=font_div, anchor="mm")

    if layout["sprocket_w"] > 0:
        sw = layout["sprocket_w"]
        y_top = mosaic_y0 - 2
        y_bot = mosaic_y0 + mosaic_h + 2
        draw.rectangle([0, y_top, sw - 2, y_bot], fill=0)
        draw.rectangle([width - sw + 1, y_top, width - 1, y_bot], fill=0)
        for sy in range(y_top + 4, y_bot - 6, 16):
            draw.rectangle([2, sy, sw - 5, sy + 7], fill=1)
            draw.rectangle([width - sw + 4, sy, width - 3, sy + 7], fill=1)

    if not layout["empty"] and show_timeline:
        show_hours = duration_sec >= 3600
        if layout["timeline_left_w"] > 0:
            axis_x = layout["sprocket_w"] + layout["timeline_left_w"] - 4
            grid_y0 = mosaic_y0 + layout["timeline_top_h"]
            rows = layout["rows"]
            th = layout["th"]
            gap = layout["gap"]
            draw.line([(axis_x, grid_y0), (axis_x, mosaic_y0 + mosaic_h - 1)], fill=0, width=2)
            last_lbl_y = -999
            for r in range(rows):
                ry = grid_y0 + r * (th + gap) + th // 2
                is_last = r == rows - 1
                if r == 0 or is_last or (ry - last_lbl_y >= 34 and (mosaic_y0 + mosaic_h - 16 - ry) >= 18):
                    frac = r / max(1, rows - 1) if rows > 1 else 0.0
                    lbl = _format_axis_time(duration_sec * frac, show_hours)
                    draw.line([(axis_x - 5, ry), (axis_x, ry)], fill=0, width=2)
                    draw.text((axis_x - 7, ry), lbl, fill=0, font=font_axis, anchor="rm")
                    last_lbl_y = ry
        elif layout["timeline_top_h"] > 0:
            axis_y = mosaic_y0 + layout["timeline_top_h"] - 4
            cols = layout["cols"]
            tw = layout["tw"]
            gap = layout["gap"]
            gx0 = layout["grid_x0"]
            draw.line([(gx0, axis_y), (gx0 + layout["grid_w"] - 1, axis_y)], fill=0, width=2)
            last_lbl_x = -999
            for c in range(cols):
                cx = gx0 + c * (tw + gap) + tw // 2
                is_last = c == cols - 1
                if c == 0 or is_last or (cx - last_lbl_x >= 48 and (gx0 + layout["grid_w"] - 42 - cx) >= 34):
                    frac = c / max(1, cols - 1) if cols > 1 else 0.0
                    lbl = _format_axis_time(duration_sec * frac, show_hours)
                    draw.line([(cx, axis_y - 4), (cx, axis_y)], fill=0, width=2)
                    anchor = "lm" if c == 0 else ("rm" if is_last else "mm")
                    draw.text((cx, axis_y - 10), lbl, fill=0, font=font_axis, anchor=anchor)
                    last_lbl_x = cx
    elif layout["empty"]:
        _draw_dashed_rect(
            draw,
            (layout["grid_x0"], mosaic_y0 + 12, width - layout["sprocket_w"] - 6, mosaic_y0 + mosaic_h - 12),
            dash=6,
            gap=4,
        )
        cx = (layout["grid_x0"] + width - layout["sprocket_w"]) // 2
        draw.text((cx, mosaic_y0 + mosaic_h // 2 - 10), "Załaduj plik wideo i wyciągnij klatki,", fill=0, font=font_empty, anchor="mm")
        draw.text((cx, mosaic_y0 + mosaic_h // 2 + 12), "aby zobaczyć mozaikę osi czasu.", fill=0, font=font_empty, anchor="mm")

    foot_y = mosaic_y0 + mosaic_h + 6
    draw.line([(8, foot_y), (width - 9, foot_y)], fill=0, width=1)
    mosaic_cm = round(mosaic_h / DOTS_PER_MM / 10.0, 1)
    total_cm = round(total_h / DOTS_PER_MM / 10.0, 1)
    draw.text((width // 2, foot_y + 13), f"KONIEC • MOZAIKA {mosaic_cm} cm • CAŁOŚĆ {total_cm} cm", fill=0, font=font_div, anchor="mm")

    return bw, {
        "orientation": "vertical",
        "flow_direction": flow_direction,
        "width": bw.width,
        "height": bw.height,
        "print_width": bw.width,
        "print_height": bw.height,
        "length_cm": total_cm,
        "mosaic_length_cm": mosaic_cm,
        "columns": layout["cols"],
        "rows": layout["rows"],
        "thumb_width": layout["tw"],
        "thumb_height": layout["th"],
        "frames_used": num_frames,
    }


def _render_horizontal_movie(
    movie: dict[str, Any],
    poster_img: Image.Image | None,
    strip_height: int,
) -> tuple[Image.Image, dict[str, Any]]:
    """Render horizontal filmstrip (`height = 384 px`, length grows left->right along roll)."""
    frames_raw = movie.get("frames") or []
    num_frames = len(frames_raw)
    duration_sec = float(movie.get("duration_sec") or 0.0)
    frame_rotate = int(movie.get("frame_rotate") or 0)
    raw_aspect = float(movie.get("aspect_ratio") or (16.0 / 9.0))
    effective_aspect = (1.0 / raw_aspect) if frame_rotate in (90, 270) else raw_aspect
    flow_direction = str(movie.get("flow_direction") or "ltr")
    if flow_direction not in ("ltr", "ttb"):
        flow_direction = "ltr"

    cm_per_hour = float(movie.get("cm_per_hour") or 10.0)
    cross_opt = movie.get("columns", "auto")
    fit_scale = bool(movie.get("fit_scale", True))
    gap_px = int(movie.get("gap_px", 2))
    show_timeline = bool(movie.get("show_timeline", True))
    sprockets = bool(movie.get("sprockets", True))
    dither_mode = str(movie.get("dither") or "atkinson")
    gamma = float(movie.get("gamma") or 1.25)
    sharpen = bool(movie.get("sharpen", True))
    autocontrast = bool(movie.get("autocontrast", True))

    header_spec = _prepare_horizontal_header(
        movie=movie,
        poster_img=poster_img,
        height=strip_height,
        num_frames=num_frames,
        duration_sec=duration_sec,
        cm_per_hour=cm_per_hour,
    )
    layout = _compute_horizontal_mosaic_layout(
        num_frames=num_frames,
        duration_sec=duration_sec,
        aspect_ratio=effective_aspect,
        cm_per_hour=cm_per_hour,
        cross_count_opt=cross_opt,
        fit_scale=fit_scale,
        gap_px=gap_px,
        show_timeline=show_timeline,
        sprockets=sprockets,
        flow_direction=flow_direction,
        height=strip_height,
    )

    header_w = header_spec["header_w"]
    divider_w = 28
    mosaic_x0 = header_w + divider_w
    mosaic_w = layout["mosaic_w"]
    footer_w = 28
    total_w = mosaic_x0 + mosaic_w + footer_w

    gray = Image.new("L", (total_w, strip_height), 255)

    if poster_img is not None and header_spec["poster_box"] is not None:
        px, py, pw, ph = header_spec["poster_box"]
        p_fit = ImageOps.fit(poster_img.convert("L"), (pw, ph), method=Image.Resampling.LANCZOS)
        p_enh = _enhance_gray(p_fit, autocontrast=autocontrast, gamma=gamma, sharpen=sharpen)
        gray.paste(p_enh, (px, py))

    if not layout["empty"]:
        cols = layout["cols"]
        rows = layout["rows"]
        tw = layout["tw"]
        th = layout["th"]
        gap = layout["gap"]
        grid_x0 = mosaic_x0 + 4 + layout["timeline_left_w"]
        gy0 = layout["grid_y0"]
        thumbs = _load_and_prep_frames(frames_raw, frame_rotate, tw, th, autocontrast, gamma, sharpen)
        for idx, thumb in enumerate(thumbs):
            c, r = _cell_coords(idx, rows, cols, flow_direction)
            fx = grid_x0 + c * (tw + gap)
            fy = gy0 + r * (th + gap)
            gray.paste(thumb, (fx, fy))

    bw = _dither(gray, dither_mode)
    draw = ImageDraw.Draw(bw)

    _draw_horizontal_header_1bit(draw, header_spec, strip_height)

    font_div = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 12)
    font_axis = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 10)
    font_empty = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)

    # Vertical divider bar between header and mosaic
    div_x = header_w + 4
    draw.rectangle([div_x, 0, div_x + 20, strip_height - 1], fill=0)
    dur_lbl = _format_duration(duration_sec) if duration_sec > 0 else "—"
    _paste_rotated_text(
        bw,
        (div_x + 10, strip_height // 2),
        f"OŚ CZASU • {dur_lbl} • {num_frames} KLATEK",
        font_div,
        fill=1,
        bg=0,
        angle=90,
    )

    # Horizontal filmstrip sprocket perforations (top & bottom of mosaic)
    if layout["sprocket_h"] > 0:
        sh = layout["sprocket_h"]
        x_left = mosaic_x0 - 2
        x_right = mosaic_x0 + mosaic_w + 1
        draw.rectangle([x_left, 0, x_right, sh - 2], fill=0)
        draw.rectangle([x_left, strip_height - sh + 1, x_right, strip_height - 1], fill=0)
        for sx in range(x_left + 4, x_right - 6, 16):
            draw.rectangle([sx, 2, sx + 7, sh - 5], fill=1)
            draw.rectangle([sx, strip_height - sh + 4, sx + 7, strip_height - 3], fill=1)

    # Timeline axis
    if not layout["empty"] and show_timeline:
        show_hours = duration_sec >= 3600
        if layout["timeline_top_h"] > 0:
            axis_y = layout["sprocket_h"] + layout["timeline_top_h"] - 4
            grid_x0 = mosaic_x0 + 4 + layout["timeline_left_w"]
            cols = layout["cols"]
            tw = layout["tw"]
            gap = layout["gap"]
            grid_w_used = cols * tw + max(0, cols - 1) * gap
            draw.line([(grid_x0, axis_y), (grid_x0 + grid_w_used - 1, axis_y)], fill=0, width=2)
            last_lbl_x = -999
            for c in range(cols):
                cx = grid_x0 + c * (tw + gap) + tw // 2
                is_last = c == cols - 1
                if c == 0 or is_last or (cx - last_lbl_x >= 48 and (grid_x0 + grid_w_used - 42 - cx) >= 34):
                    frac = c / max(1, cols - 1) if cols > 1 else 0.0
                    lbl = _format_axis_time(duration_sec * frac, show_hours)
                    draw.line([(cx, axis_y - 5), (cx, axis_y)], fill=0, width=2)
                    anchor = "lm" if c == 0 else ("rm" if is_last else "mm")
                    draw.text((cx, axis_y - 12), lbl, fill=0, font=font_axis, anchor=anchor)
                    last_lbl_x = cx
        elif layout["timeline_left_w"] > 0:
            axis_x = mosaic_x0 + layout["timeline_left_w"] - 2
            gy0 = layout["grid_y0"]
            rows = layout["rows"]
            th = layout["th"]
            gap = layout["gap"]
            draw.line([(axis_x, gy0), (axis_x, gy0 + layout["grid_h"] - 1)], fill=0, width=2)
            last_lbl_y = -999
            for r in range(rows):
                ry = gy0 + r * (th + gap) + th // 2
                is_last = r == rows - 1
                if r == 0 or is_last or (ry - last_lbl_y >= 34 and (gy0 + layout["grid_h"] - 16 - ry) >= 18):
                    frac = r / max(1, rows - 1) if rows > 1 else 0.0
                    lbl = _format_axis_time(duration_sec * frac, show_hours)
                    draw.line([(axis_x - 5, ry), (axis_x, ry)], fill=0, width=2)
                    draw.text((axis_x - 7, ry), lbl, fill=0, font=font_axis, anchor="rm")
                    last_lbl_y = ry
    elif layout["empty"]:
        sh = layout["sprocket_h"]
        _draw_dashed_rect(
            draw,
            (mosaic_x0 + 8, sh + 10, mosaic_x0 + mosaic_w - 8, strip_height - sh - 10),
            dash=6,
            gap=4,
        )
        cx = mosaic_x0 + mosaic_w // 2
        draw.text((cx, strip_height // 2 - 10), "Załaduj wideo i wyciągnij klatki,", fill=0, font=font_empty, anchor="mm")
        draw.text((cx, strip_height // 2 + 12), "aby zobaczyć mozaikę poziomą.", fill=0, font=font_empty, anchor="mm")

    # Right footer
    foot_x = mosaic_x0 + mosaic_w + 4
    draw.line([(foot_x, 8), (foot_x, strip_height - 9)], fill=0, width=1)
    mosaic_cm = round(mosaic_w / DOTS_PER_MM / 10.0, 1)
    total_cm = round(total_w / DOTS_PER_MM / 10.0, 1)
    _paste_rotated_text(
        bw,
        (foot_x + 12, strip_height // 2),
        f"KONIEC • MOZAIKA {mosaic_cm} cm • CAŁOŚĆ {total_cm} cm",
        font_div,
        fill=0,
        bg=1,
        angle=90,
    )

    return bw, {
        "orientation": "horizontal",
        "flow_direction": flow_direction,
        "width": bw.width,
        "height": bw.height,
        "print_width": strip_height,
        "print_height": total_w,
        "length_cm": total_cm,
        "mosaic_length_cm": mosaic_cm,
        "columns": layout["cols"],
        "rows": layout["rows"],
        "thumb_width": layout["tw"],
        "thumb_height": layout["th"],
        "frames_used": num_frames,
    }


def render_movie_souvenir(
    movie: dict[str, Any],
    width: int = DEFAULT_WIDTH,
) -> tuple[Image.Image, dict[str, Any]]:
    """Render a movie souvenir ticket + chronological keyframe mosaic.

    Supports both:
    - `layout_orientation == "horizontal"` (default): renders a landscape filmstrip
      (`height = 384 px`, length grows left-to-right along the paper roll).
    - `layout_orientation == "vertical"`: renders a portrait strip (`width = 384 px`).
    """
    poster_img: Image.Image | None = None
    poster_b64 = movie.get("poster_b64")
    if poster_b64:
        try:
            poster_img = _b64_to_image(str(poster_b64))
        except Exception:
            poster_img = None

    layout_orientation = str(movie.get("layout_orientation") or "horizontal").strip().lower()
    if layout_orientation == "vertical":
        return _render_vertical_movie(movie, poster_img, width=width)
    return _render_horizontal_movie(movie, poster_img, strip_height=width)
