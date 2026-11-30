"""1-bit 384px thermal text note & checklist renderer."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PIL import Image, ImageDraw

from printer import DEFAULT_WIDTH, load_font
from supplement_renderer import _draw_dashed_rect, _wrap_text


def _draw_note(note: dict[str, Any], width: int, draw: ImageDraw.ImageDraw) -> int:
    font_size = max(12, min(36, int(note.get("font_size", 18))))
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], min(26, font_size + 4))
    font_body = load_font(["arial.ttf", "DejaVuSans.ttf"], font_size)
    font_small = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 12)

    align = str(note.get("align", "left"))
    frame = str(note.get("frame", "simple"))
    pad = 12 if frame != "none" else 6
    inner_w = width - 2 * pad
    line_h = round(font_size * 1.28)
    y = pad

    title = (note.get("title") or "").strip()
    if title:
        title_lines = _wrap_text(draw, title, font_title, inner_w - 12)
        bar_h = len(title_lines) * (font_size + 8) + 8
        draw.rectangle([pad, y, width - pad, y + bar_h], fill=0)
        ty = y + 5
        for tl in title_lines:
            draw.text((width // 2, ty), tl, fill=1, font=font_title, anchor="ma")
            ty += font_size + 8
        y += bar_h + 10

    body = str(note.get("body") or "")
    auto_checkbox = bool(note.get("auto_checkbox", True))

    for raw_line in body.splitlines():
        stripped = raw_line.lstrip()
        is_todo = False
        text_part = raw_line
        if auto_checkbox:
            for prefix in ("- [] ", "- [ ] ", "[] ", "[ ] ", "- []", "[]"):
                if stripped.startswith(prefix):
                    is_todo = True
                    text_part = stripped[len(prefix):].lstrip()
                    break

        if is_todo:
            cb_size = max(14, min(20, font_size))
            wrapped = _wrap_text(draw, text_part, font_body, inner_w - cb_size - 10) or [""]
            draw.rectangle([pad + 2, y + 2, pad + 2 + cb_size, y + 2 + cb_size], outline=0, width=2)
            for idx, wl in enumerate(wrapped):
                draw.text((pad + cb_size + 10, y), wl, fill=0, font=font_body)
                y += line_h
        else:
            wrapped = _wrap_text(draw, text_part, font_body, inner_w)
            if not wrapped:
                y += max(8, line_h // 2)
                continue
            for wl in wrapped:
                if align == "center":
                    draw.text((width // 2, y), wl, fill=0, font=font_body, anchor="ma")
                elif align == "right":
                    draw.text((width - pad, y), wl, fill=0, font=font_body, anchor="ra")
                else:
                    draw.text((pad, y), wl, fill=0, font=font_body)
                y += line_h

    if note.get("include_timestamp"):
        y += 6
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        draw.line([(pad, y), (width - pad, y)], fill=0, width=1)
        y += 6
        draw.text((width - pad, y), stamp, fill=0, font=font_small, anchor="ra")
        y += 16

    y += pad
    if frame == "simple":
        draw.rectangle([3, 3, width - 4, y - 4], outline=0, width=2)
    elif frame == "double":
        draw.rectangle([2, 2, width - 3, y - 3], outline=0, width=2)
        draw.rectangle([6, 6, width - 7, y - 7], outline=0, width=1)
    elif frame == "dashed":
        _draw_dashed_rect(draw, (3, 3, width - 4, y - 4), dash=6, gap=4)

    return max(60, y)


def render_note_image(note: dict[str, Any], width: int = DEFAULT_WIDTH) -> Image.Image:
    """Render a text note to a 1-bit 384px thermal image."""
    scratch = Image.new("1", (width, 1), 1)
    total_h = _draw_note(note, width, ImageDraw.Draw(scratch))
    img = Image.new("1", (width, total_h), 1)
    _draw_note(note, width, ImageDraw.Draw(img))
    return img
