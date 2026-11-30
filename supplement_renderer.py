"""1-bit 384px thermal schedule renderer & weekly packing calculator for supplements and medications."""

from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw

from printer import DEFAULT_WIDTH, load_font

DEFAULT_DAYS = ["Pn", "Wt", "Śr", "Cz", "Pt", "Sb", "Nd"]


def get_default_schedule() -> dict[str, Any]:
    """Return a generic demo supplement schedule."""
    all_req = ["required"] * 7
    alt_req_opt = ["required", "optional", "required", "optional", "required", "optional", "required"]
    return {
        "title": "SUPLEMENTACJA",
        "subtitle": "HARMONOGRAM TYGODNIOWY",
        "week_label": "Tydzień: _______ - _______",
        "days": list(DEFAULT_DAYS),
        "include_packing": True,
        "notes_title": "UWAGI:",
        "notes_body": "Przykładowy harmonogram. Dostosuj pozycje, dawki i dni do własnych potrzeb.",
        "sections": [
            {
                "name": "1. RANO / ŚNIADANIE",
                "subtitle": "z posiłkiem zawierającym tłuszcz",
                "items": [
                    {
                        "name": "Witamina D3 2000 j.m.",
                        "note": "",
                        "dose": 1,
                        "unit": "kaps.",
                        "days": list(all_req),
                    },
                    {
                        "name": "Omega-3",
                        "note": "",
                        "dose": 1,
                        "unit": "kaps.",
                        "days": list(all_req),
                    },
                ],
            },
            {
                "name": "2. POPOŁUDNIE",
                "subtitle": "",
                "items": [
                    {
                        "name": "Witamina C 500 mg",
                        "note": "opcjonalnie w dni zwiększonego wysiłku",
                        "dose": 1,
                        "unit": "tabl.",
                        "days": list(alt_req_opt),
                    },
                ],
            },
            {
                "name": "3. WIECZÓR",
                "subtitle": "do kolacji lub przed snem",
                "items": [
                    {
                        "name": "Magnez (cytrynian)",
                        "note": "",
                        "dose": 1,
                        "unit": "tabl.",
                        "days": list(all_req),
                    },
                ],
            },
        ],
    }


def _fmt_qty(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.2f}".rstrip("0").rstrip(".")


def calculate_packing_summary(schedule: dict[str, Any]) -> list[dict[str, Any]]:
    """Aggregate weekly supplement/medication quantities to pack."""
    days_count = len(schedule.get("days") or DEFAULT_DAYS)
    aggregated: dict[tuple[str, str], dict[str, Any]] = {}

    for section in schedule.get("sections", []):
        for item in section.get("items", []):
            name = (item.get("name") or "").strip()
            if not name:
                continue
            unit = (item.get("unit") or "szt.").strip() or "szt."
            try:
                dose = float(item.get("dose", 1) or 0)
            except (TypeError, ValueError):
                dose = 1.0

            day_states = list(item.get("days") or [])
            while len(day_states) < days_count:
                day_states.append("off")

            req_days = sum(1 for s in day_states[:days_count] if s == "required")
            opt_days = sum(1 for s in day_states[:days_count] if s == "optional")
            if req_days == 0 and opt_days == 0:
                continue

            key = (name, unit)
            if key not in aggregated:
                aggregated[key] = {
                    "name": name,
                    "unit": unit,
                    "req_qty": 0.0,
                    "opt_qty": 0.0,
                    "req_days": 0,
                    "opt_days": 0,
                }
            entry = aggregated[key]
            entry["req_qty"] += dose * req_days
            entry["opt_qty"] += dose * opt_days
            entry["req_days"] += req_days
            entry["opt_days"] += opt_days

    summary: list[dict[str, Any]] = []
    for entry in aggregated.values():
        req_q = entry["req_qty"]
        opt_q = entry["opt_qty"]
        max_q = req_q + opt_q
        unit = entry["unit"]
        if opt_q > 0:
            qty_text = f"{_fmt_qty(req_q)}-{_fmt_qty(max_q)} {unit}"
        else:
            qty_text = f"{_fmt_qty(req_q)} {unit}"
        summary.append({
            "name": entry["name"],
            "unit": unit,
            "required_qty": round(req_q, 2),
            "optional_qty": round(opt_q, 2),
            "max_qty": round(max_q, 2),
            "required_days": entry["req_days"],
            "optional_days": entry["opt_days"],
            "qty_text": qty_text,
        })
    return summary


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
    if not text:
        return []
    lines: list[str] = []
    for paragraph in text.splitlines():
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for w in words[1:]:
            test = f"{current} {w}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = test
            else:
                lines.append(current)
                current = w
        lines.append(current)
    return lines


def _draw_dashed_rect(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], dash: int = 4, gap: int = 3) -> None:
    x0, y0, x1, y1 = box
    step = dash + gap
    for x in range(x0, x1 + 1, step):
        draw.line([(x, y0), (min(x + dash - 1, x1), y0)], fill=0, width=2)
        draw.line([(x, y1), (min(x + dash - 1, x1), y1)], fill=0, width=2)
    for y in range(y0, y1 + 1, step):
        draw.line([(x0, y), (x0, min(y + dash - 1, y1))], fill=0, width=2)
        draw.line([(x1, y), (x1, min(y + dash - 1, y1))], fill=0, width=2)


def _draw_dotted_hline(draw: ImageDraw.ImageDraw, x0: int, x1: int, y: int) -> None:
    for x in range(x0, x1, 6):
        draw.line([(x, y), (min(x + 2, x1), y)], fill=0, width=1)


def _draw_schedule(schedule: dict[str, Any], width: int, draw: ImageDraw.ImageDraw) -> int:
    """Draw the schedule onto `draw` and return the total required pixel height."""
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 24)
    font_subtitle = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 15)
    font_sec = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 15)
    font_item = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 15)
    font_note = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)
    font_days = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)
    font_small = load_font(["arial.ttf", "DejaVuSans.ttf"], 12)

    pad = 8
    y = 6

    title = (schedule.get("title") or "SUPLEMENTACJA").strip()
    subtitle = (schedule.get("subtitle") or "").strip()
    box_top = y
    y += 8
    if title:
        for line in _wrap_text(draw, title, font_title, width - 2 * pad - 12):
            draw.text((width // 2, y), line, fill=0, font=font_title, anchor="ma")
            y += 28
    if subtitle:
        for line in _wrap_text(draw, subtitle, font_subtitle, width - 2 * pad - 12):
            draw.text((width // 2, y), line, fill=0, font=font_subtitle, anchor="ma")
            y += 20
    y += 4
    draw.rectangle([pad, box_top, width - pad, y], outline=0, width=2)
    y += 8

    week_label = (schedule.get("week_label") or "").strip()
    if week_label:
        draw.text((width // 2, y), week_label, fill=0, font=font_note, anchor="ma")
        y += 20

    days = list(schedule.get("days") or DEFAULT_DAYS)
    num_days = max(1, len(days))
    col_left = pad + 4
    col_right = width - pad - 4
    col_step = (col_right - col_left) / num_days
    col_centers = [round(col_left + (i + 0.5) * col_step) for i in range(num_days)]

    for section in schedule.get("sections", []):
        sec_name = (section.get("name") or "").strip()
        sec_sub = (section.get("subtitle") or "").strip()
        items = section.get("items") or []

        y += 4
        bar_h = 24
        draw.rectangle([pad, y, width - pad, y + bar_h], fill=0)
        draw.text((pad + 6, y + 4), sec_name, fill=1, font=font_sec)
        y += bar_h + 4

        if sec_sub:
            for line in _wrap_text(draw, sec_sub, font_note, width - 2 * pad - 8):
                draw.text((pad + 6, y), line, fill=0, font=font_note)
                y += 16

        for idx, d_label in enumerate(days):
            draw.text((col_centers[idx], y), d_label, fill=0, font=font_days, anchor="ma")
        y += 18
        draw.line([(pad, y), (width - pad, y)], fill=0, width=1)
        y += 5

        for item_idx, item in enumerate(items):
            name = (item.get("name") or "").strip()
            note = (item.get("note") or "").strip()
            day_states = list(item.get("days") or [])

            if name:
                for line in _wrap_text(draw, name, font_item, width - 2 * pad - 8):
                    draw.text((pad + 6, y), line, fill=0, font=font_item)
                    y += 18
            if note:
                for line in _wrap_text(draw, note, font_note, width - 2 * pad - 8):
                    draw.text((pad + 6, y), line, fill=0, font=font_note)
                    y += 16

            y += 2
            box_size = 22
            half = box_size // 2
            for d_idx in range(num_days):
                state = day_states[d_idx] if d_idx < len(day_states) else "off"
                cx = col_centers[d_idx]
                bx0, by0, bx1, by1 = cx - half, y, cx + half, y + box_size
                if state == "required":
                    draw.rectangle([bx0, by0, bx1, by1], outline=0, width=2)
                elif state == "optional":
                    _draw_dashed_rect(draw, (bx0, by0, bx1, by1), dash=4, gap=3)
                else:
                    draw.line([(cx - 5, y + half), (cx + 5, y + half)], fill=0, width=2)
            y += box_size + 7

            if item_idx < len(items) - 1:
                _draw_dotted_hline(draw, pad + 2, width - pad - 2, y)
                y += 6

    y += 4
    draw.line([(pad, y), (width - pad, y)], fill=0, width=1)
    y += 8
    draw.rectangle([pad + 4, y, pad + 18, y + 14], outline=0, width=2)
    draw.text((pad + 24, y), "zalecany dzień", fill=0, font=font_small)

    mid_x = width // 2 - 4
    _draw_dashed_rect(draw, (mid_x, y, mid_x + 14, y + 14), dash=3, gap=2)
    draw.text((mid_x + 20, y), "dzień opcjonalny", fill=0, font=font_small)
    y += 22

    notes_title = (schedule.get("notes_title") or "").strip()
    notes_body = (schedule.get("notes_body") or "").strip()
    if notes_title or notes_body:
        y += 2
        if notes_title:
            draw.text((pad + 4, y), notes_title, fill=0, font=font_days)
            y += 16
        if notes_body:
            for line in _wrap_text(draw, notes_body, font_small, width - 2 * pad - 8):
                draw.text((pad + 4, y), line, fill=0, font=font_small)
                y += 15

    if schedule.get("include_packing"):
        summary = calculate_packing_summary(schedule)
        if summary:
            y += 8
            draw.rectangle([pad, y, width - pad, y + 24], fill=0)
            draw.text((pad + 6, y + 4), "PAKIET NA TYDZIEŃ (DO SPAKOWANIA)", fill=1, font=font_sec)
            y += 30
            for row in summary:
                qty_str = row["qty_text"]
                qty_bbox = draw.textbbox((0, 0), qty_str, font=font_days)
                qty_w = qty_bbox[2] - qty_bbox[0]
                max_name_w = width - 2 * pad - qty_w - 28
                draw.rectangle([pad + 4, y + 2, pad + 16, y + 14], outline=0, width=2)
                name_lines = _wrap_text(draw, row["name"], font_note, max(80, max_name_w))
                draw.text((pad + 22, y), name_lines[0], fill=0, font=font_note)
                draw.text((width - pad - 4, y), qty_str, fill=0, font=font_days, anchor="ra")
                y += 18
                for extra in name_lines[1:]:
                    draw.text((pad + 22, y), extra, fill=0, font=font_note)
                    y += 15
                _draw_dotted_hline(draw, pad + 4, width - pad - 4, y)
                y += 5

    return y + 10


def render_schedule_image(schedule: dict[str, Any], width: int = DEFAULT_WIDTH) -> Image.Image:
    """Render the full supplement/medication schedule to a crisp 1-bit 384px image."""
    scratch = Image.new("1", (width, 1), 1)
    total_h = _draw_schedule(schedule, width, ImageDraw.Draw(scratch))
    img = Image.new("1", (width, total_h), 1)
    _draw_schedule(schedule, width, ImageDraw.Draw(img))
    return img


def render_packing_ticket(schedule: dict[str, Any], width: int = DEFAULT_WIDTH) -> Image.Image:
    """Render a standalone compact weekly packing checklist ticket."""
    summary = calculate_packing_summary(schedule)
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 20)
    font_sec = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 14)
    font_note = load_font(["arial.ttf", "DejaVuSans.ttf"], 13)
    font_days = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 13)

    pad = 8
    est_h = 110 + max(1, len(summary)) * 34
    img = Image.new("1", (width, est_h), 1)
    draw = ImageDraw.Draw(img)

    y = 8
    draw.rectangle([pad, y, width - pad, y + 32], fill=0)
    draw.text((width // 2, y + 6), "LISTA PAKOWANIA", fill=1, font=font_title, anchor="ma")
    y += 40

    title = (schedule.get("title") or "SUPLEMENTACJA").strip()
    draw.text((width // 2, y), title, fill=0, font=font_sec, anchor="ma")
    y += 22
    draw.line([(pad, y), (width - pad, y)], fill=0, width=1)
    y += 8

    if not summary:
        draw.text((width // 2, y), "Brak pozycji do spakowania", fill=0, font=font_note, anchor="ma")
        y += 28
    else:
        for row in summary:
            qty_str = row["qty_text"]
            qty_bbox = draw.textbbox((0, 0), qty_str, font=font_days)
            qty_w = qty_bbox[2] - qty_bbox[0]
            max_name_w = width - 2 * pad - qty_w - 28
            draw.rectangle([pad + 4, y + 2, pad + 16, y + 14], outline=0, width=2)
            name_lines = _wrap_text(draw, row["name"], font_note, max(80, max_name_w))
            draw.text((pad + 22, y), name_lines[0], fill=0, font=font_note)
            draw.text((width - pad - 4, y), qty_str, fill=0, font=font_days, anchor="ra")
            y += 18
            for extra in name_lines[1:]:
                draw.text((pad + 22, y), extra, fill=0, font=font_note)
                y += 15
            _draw_dotted_hline(draw, pad + 4, width - pad - 4, y)
            y += 6

    y += 8
    return img.crop((0, 0, width, min(est_h, y)))
