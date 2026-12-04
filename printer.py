"""Core ESC/POS thermal printer engine, diagnostics, and multi-strip image processor for FDT4-0 / FDT4-1."""

from __future__ import annotations

import asyncio
import io
import time
from pathlib import Path
from typing import Any, Callable

import serial
import serial.tools.list_ports
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

DEFAULT_PORT = "COM6"
DEFAULT_WIDTH = 384   # Standard 57/58mm thermal head width in dots (48 bytes/row, ~203 DPI)
DEFAULT_FEED = 4      # Blank feed units after each job/strip (~1.2 cm)
BAND_HEIGHT = 48      # Rows per GS v 0 command to avoid overflowing printer RAM
CHUNK_BYTES = 256     # Serial write chunk size for Bluetooth SPP stability
DOTS_PER_MM = 8.0     # 203 DPI ≈ 8 dots/mm

# WalkPrint / Cat Printer BLE protocol constants (0x51 0x78 ...)
CAT_WRITE_UUIDS = [
    "0000ae01-0000-1000-8000-00805f9b34fb",
    "0000ff02-0000-1000-8000-00805f9b34fb",
]
CAT_NOTIFY_UUIDS = [
    "0000ae02-0000-1000-8000-00805f9b34fb",
    "0000ff01-0000-1000-8000-00805f9b34fb",
]
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"


def list_serial_ports() -> list[dict[str, str | bool]]:
    """Return available serial ports, prioritizing outgoing Bluetooth SPP ports."""
    ports = []
    for p in serial.tools.list_ports.comports():
        desc = p.description or ""
        hwid = p.hwid or ""
        is_bt = "bluetooth" in desc.lower() or "bth" in hwid.lower()
        is_outgoing_bt = is_bt and "000000000000" not in hwid
        ports.append({
            "device": p.device,
            "description": desc,
            "hwid": hwid,
            "is_bluetooth": is_bt,
            "is_outgoing_bt": is_outgoing_bt,
        })
    ports.sort(key=lambda item: (not bool(item["is_outgoing_bt"]), not bool(item["is_bluetooth"]), str(item["device"])))
    return ports


def _read_escpos_reply(ser: serial.Serial, cmd: bytes, max_bytes: int = 32, wait_s: float = 0.12) -> bytes:
    ser.reset_input_buffer()
    ser.write(cmd)
    ser.flush()
    time.sleep(wait_s)
    waiting = ser.in_waiting
    if waiting > 0:
        return ser.read(min(max_bytes, waiting))
    return ser.read(1)


def check_printer_status(port_name: str) -> dict[str, object]:
    """Query FDT4-0 status via DLE EOT 1 (printer) and DLE EOT 4 (paper sensor)."""
    with serial.Serial(port_name, baudrate=9600, timeout=1.5, write_timeout=5) as ser:
        status_byte = _read_escpos_reply(ser, b"\x10\x04\x01", max_bytes=1, wait_s=0.08)
        paper_byte = _read_escpos_reply(ser, b"\x10\x04\x04", max_bytes=1, wait_s=0.08)

    printer_ok = status_byte == b"\x1e"
    paper_ok = paper_byte == b"\x12"
    return {
        "connected": True,
        "port": port_name,
        "printer_ready": printer_ok,
        "paper_loaded": paper_ok,
        "status_hex": status_byte.hex() if status_byte else None,
        "paper_hex": paper_byte.hex() if paper_byte else None,
    }


def run_spp_diagnostics(port_name: str) -> dict[str, Any]:
    """Probe all ESC/POS DLE EOT (1..4) sensors and GS I device info over Bluetooth SPP."""
    results: dict[str, Any] = {
        "port": port_name,
        "connected": False,
        "sensors": {},
        "device_info": {},
    }
    with serial.Serial(port_name, baudrate=9600, timeout=1.0, write_timeout=5) as ser:
        results["connected"] = True
        dle_queries = {
            "dle_eot_1_printer": b"\x10\x04\x01",
            "dle_eot_2_offline": b"\x10\x04\x02",
            "dle_eot_3_error": b"\x10\x04\x03",
            "dle_eot_4_paper": b"\x10\x04\x04",
        }
        for key, cmd in dle_queries.items():
            raw = _read_escpos_reply(ser, cmd, max_bytes=4, wait_s=0.1)
            val = raw[0] if raw else None
            results["sensors"][key] = {
                "hex": raw.hex() if raw else None,
                "byte": val,
                "bits": f"{val:08b}" if val is not None else None,
            }

        # Decode known FDT4-0 / ESC/POS bits
        b1 = results["sensors"]["dle_eot_1_printer"]["byte"]
        b2 = results["sensors"]["dle_eot_2_offline"]["byte"]
        b3 = results["sensors"]["dle_eot_3_error"]["byte"]
        b4 = results["sensors"]["dle_eot_4_paper"]["byte"]
        results["decoded"] = {
            "printer_ready": b1 == 0x1E if b1 is not None else None,
            "offline": bool(b1 & 0x08) if b1 is not None else None,
            "cover_open": bool(b2 & 0x04) if b2 is not None else None,
            "feed_button_pressed": bool(b2 & 0x08) if b2 is not None else None,
            "recoverable_error": bool(b3 & 0x20) if b3 is not None else None,
            "unrecoverable_error": bool(b3 & 0x40) if b3 is not None else None,
            "paper_loaded": b4 == 0x12 if b4 is not None else None,
            "paper_out": bool(b4 & 0x60) if b4 is not None else None,
        }

        gs_i_queries = {
            "gs_i_1_model_id": b"\x1D\x49\x01",
            "gs_i_2_type_id": b"\x1D\x49\x02",
            "gs_i_3_firmware": b"\x1D\x49\x03",
            "gs_i_65_firmware_str": b"\x1D\x49\x41",
            "gs_i_66_manufacturer": b"\x1D\x49\x42",
            "gs_i_67_model_name": b"\x1D\x49\x43",
        }
        for key, cmd in gs_i_queries.items():
            raw = _read_escpos_reply(ser, cmd, max_bytes=48, wait_s=0.15)
            results["device_info"][key] = {
                "hex": raw.hex() if raw else None,
                "text": raw.decode("ascii", errors="replace").strip("\x00\r\n ") if raw else None,
            }

    return results


def _crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def _build_cat_packet(cmd: int, payload: bytes = b"\x00") -> bytes:
    length = len(payload)
    body = bytes([0x51, 0x78, cmd, 0x00, length & 0xFF, (length >> 8) & 0xFF]) + payload
    return body + bytes([_crc8(payload), 0xFF])


async def _run_ble_diagnostics_async(name_filter: str = "FDT4", timeout: float = 6.0) -> dict[str, Any]:
    try:
        from bleak import BleakClient, BleakScanner
    except ImportError:
        return {"available": False, "error": "Pakiet 'bleak' nie jest zainstalowany (pip install bleak)."}

    devices = await BleakScanner.discover(timeout=timeout)
    matches = [d for d in devices if d.name and name_filter.lower() in d.name.lower()]
    if not matches:
        return {
            "available": True,
            "found": False,
            "scanned_count": len(devices),
            "devices": [{"name": d.name, "address": d.address} for d in devices if d.name],
        }

    target = matches[0]
    out: dict[str, Any] = {
        "available": True,
        "found": True,
        "name": target.name,
        "address": target.address,
        "battery_service_pct": None,
        "cat_state_hex": None,
        "cat_state_decoded": None,
        "cat_info_hex": None,
        "characteristics": [],
    }

    async with BleakClient(target.address, timeout=10.0) as client:
        write_char = None
        notify_char = None
        for svc in client.services:
            for ch in svc.characteristics:
                out["characteristics"].append({"uuid": ch.uuid, "props": list(ch.properties)})
                u = ch.uuid.lower()
                if u in CAT_WRITE_UUIDS:
                    write_char = ch.uuid
                elif u in CAT_NOTIFY_UUIDS:
                    notify_char = ch.uuid
                elif u == BATTERY_LEVEL_UUID and "read" in ch.properties:
                    try:
                        val = await client.read_gatt_char(ch.uuid)
                        if val:
                            out["battery_service_pct"] = int(val[0])
                    except Exception:
                        pass

        if write_char and notify_char:
            notifications: list[bytes] = []
            event = asyncio.Event()

            def _on_notify(_sender: Any, data: bytearray) -> None:
                notifications.append(bytes(data))
                event.set()

            await client.start_notify(notify_char, _on_notify)
            try:
                # 0xA3 = Get Device State (battery, temperature, paper, cover)
                await client.write_gatt_char(write_char, _build_cat_packet(0xA3, b"\x00"), response=False)
                try:
                    await asyncio.wait_for(event.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
                if notifications:
                    raw = notifications[-1]
                    out["cat_state_hex"] = raw.hex()
                    if len(raw) >= 13 and raw[0] == 0x51 and raw[1] == 0x78:
                        flags = raw[6]
                        out["cat_state_decoded"] = {
                            "raw_flags": f"0x{flags:02x}",
                            "no_paper": bool(flags & 0x01),
                            "cover_open": bool(flags & 0x02),
                            "overheat": bool(flags & 0x04),
                            "low_battery": bool(flags & 0x08),
                            "battery_pct_guess": int(raw[9]) if len(raw) > 9 else None,
                            "temp_c_guess": int(raw[10]) if len(raw) > 10 else None,
                        }

                # 0xA8 = Get Device / Firmware Info
                event.clear()
                notifications.clear()
                await client.write_gatt_char(write_char, _build_cat_packet(0xA8, b"\x00"), response=False)
                try:
                    await asyncio.wait_for(event.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
                if notifications:
                    out["cat_info_hex"] = notifications[-1].hex()
            finally:
                await client.stop_notify(notify_char)

    return out


def run_ble_diagnostics(name_filter: str = "FDT4") -> dict[str, Any]:
    """Synchronous wrapper for BLE diagnostics."""
    return asyncio.run(_run_ble_diagnostics_async(name_filter=name_filter))


def apply_calibration(img: Image.Image, margin_left_px: int = 0, margin_right_px: int = 0) -> Image.Image:
    """Fit `img` into `DEFAULT_WIDTH - margin_left_px - margin_right_px` to respect calibrated roll margins."""
    ml = max(0, min(80, int(margin_left_px)))
    mr = max(0, min(80, int(margin_right_px)))
    if ml == 0 and mr == 0:
        return img
    inner_w = max(120, img.width - ml - mr)
    new_h = max(1, round(img.height * (inner_w / img.width)))
    resample = Image.Resampling.NEAREST if img.mode == "1" else Image.Resampling.LANCZOS
    resized = img.resize((inner_w, new_h), resample)
    canvas = Image.new("1", (img.width, new_h), 1)
    canvas.paste(resized.convert("1"), (ml, 0))
    return canvas


def image_to_escpos_bands(img: Image.Image, band_height: int = BAND_HEIGHT) -> list[bytes]:
    """Convert a 1-bit PIL Image (mode '1') into a list of ESC/POS GS v 0 raster commands."""
    if img.mode != "1":
        img = img.convert("1")

    width, height = img.size
    width_bytes = (width + 7) // 8
    padded_width = width_bytes * 8
    if padded_width != width:
        padded = Image.new("1", (padded_width, height), 1)
        padded.paste(img, (0, 0))
        img = padded

    # In PIL mode '1', 0 = black, 255 = white.
    # In ESC/POS GS v 0, bit 1 = black (burn), bit 0 = white.
    inv = ImageOps.invert(img.convert("L")).convert("1")
    raw = inv.tobytes()

    commands: list[bytes] = []
    xL = width_bytes & 0xFF
    xH = (width_bytes >> 8) & 0xFF

    for y0 in range(0, height, band_height):
        rows = min(band_height, height - y0)
        yL = rows & 0xFF
        yH = (rows >> 8) & 0xFF
        start = y0 * width_bytes
        end = (y0 + rows) * width_bytes
        header = bytes([0x1D, 0x76, 0x30, 0x00, xL, xH, yL, yH])
        commands.append(header + raw[start:end])

    return commands


def send_escpos_on_port(
    ser: serial.Serial,
    payloads: list[bytes],
    feed_lines: int = DEFAULT_FEED,
    chunk_delay: float = 0.01,
    width_px: int = DEFAULT_WIDTH,
    heat_params: tuple[int, int, int] | None = None,
) -> None:
    """Send ESC/POS init, optional ESC 7 heat params, raster bands, and blank raster paper feed."""
    ser.write(b"\x1B\x40")
    ser.flush()
    time.sleep(0.05)

    if heat_params is not None:
        max_dots, heat_time, heat_interval = heat_params
        ser.write(bytes([0x1B, 0x37, max_dots & 0xFF, heat_time & 0xFF, heat_interval & 0xFF]))
        ser.flush()
        time.sleep(0.03)

    for cmd in payloads:
        for i in range(0, len(cmd), CHUNK_BYTES):
            ser.write(cmd[i : i + CHUNK_BYTES])
            ser.flush()
            time.sleep(chunk_delay)
        time.sleep(0.03)

    if feed_lines > 0:
        # FDT4-0 ignores standalone ESC d n; send blank GS v 0 raster rows instead.
        total_blank_rows = min(feed_lines * 24, 480)
        width_bytes = (width_px + 7) // 8
        for y0 in range(0, total_blank_rows, BAND_HEIGHT):
            rows = min(BAND_HEIGHT, total_blank_rows - y0)
            blank_cmd = bytes([
                0x1D, 0x76, 0x30, 0x00,
                width_bytes & 0xFF, (width_bytes >> 8) & 0xFF,
                rows & 0xFF, (rows >> 8) & 0xFF,
            ]) + (b"\x00" * (width_bytes * rows))
            for i in range(0, len(blank_cmd), CHUNK_BYTES):
                ser.write(blank_cmd[i : i + CHUNK_BYTES])
                ser.flush()
                time.sleep(chunk_delay)
            time.sleep(0.03)


def send_escpos(
    port_name: str,
    payloads: list[bytes],
    feed_lines: int = DEFAULT_FEED,
    chunk_delay: float = 0.01,
    width_px: int = DEFAULT_WIDTH,
    heat_params: tuple[int, int, int] | None = None,
) -> None:
    """Send ESC/POS init, raster bands, and paper feed over a serial port."""
    with serial.Serial(port_name, baudrate=9600, timeout=2, write_timeout=15) as ser:
        send_escpos_on_port(
            ser, payloads, feed_lines=feed_lines, chunk_delay=chunk_delay, width_px=width_px, heat_params=heat_params
        )


def print_strips(
    port_name: str,
    strips: list[Image.Image],
    start_strip: int = 1,
    feed_lines: int = DEFAULT_FEED,
    strip_pause: float = 2.0,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """Print one or more 1-bit strips on a single persistent Bluetooth SPP handle."""
    start_idx = max(1, start_strip)
    printed = 0
    with serial.Serial(port_name, baudrate=9600, timeout=2, write_timeout=15) as ser:
        for idx in range(start_idx, len(strips) + 1):
            strip = strips[idx - 1]
            if on_progress:
                on_progress(idx, len(strips))
            bands = image_to_escpos_bands(strip)
            send_escpos_on_port(ser, bands, feed_lines=feed_lines, width_px=strip.width)
            printed += 1
            if idx < len(strips) and strip_pause > 0:
                time.sleep(strip_pause)
    return printed


def atkinson_dither(img: Image.Image) -> Image.Image:
    """Apply Atkinson error-diffusion dithering (ideal for thermal paper)."""
    w, h = img.size
    buf = list(img.getdata())
    for y in range(h):
        row_off = y * w
        for x in range(w):
            idx = row_off + x
            old = buf[idx]
            new = 255 if old >= 128 else 0
            buf[idx] = new
            err = (old - new) / 8.0
            if x + 1 < w:
                buf[idx + 1] += err
            if x + 2 < w:
                buf[idx + 2] += err
            if y + 1 < h:
                nxt = idx + w
                if x > 0:
                    buf[nxt - 1] += err
                buf[nxt] += err
                if x + 1 < w:
                    buf[nxt + 1] += err
            if y + 2 < h:
                buf[idx + 2 * w] += err
    out = Image.new("L", (w, h))
    out.putdata([255 if v >= 128 else 0 for v in buf])
    return out.convert("1", dither=Image.Dither.NONE)


def load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the first available TrueType font from candidates, falling back to default."""
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def prepare_poster_strips(
    source: Path | bytes,
    strips: int = 1,
    strip_width: int = DEFAULT_WIDTH,
    dither_mode: str = "atkinson",
    rotate_deg: int = 0,
    markers: bool = False,
    gamma: float = 1.25,
    sharpen: bool = True,
    autocontrast: bool = True,
    cut_labels: bool = False,
    label_prefix: str = "",
) -> list[Image.Image]:
    """Load an image, enhance for thermal paper, dither, and slice vertically."""
    if isinstance(source, bytes):
        img = Image.open(io.BytesIO(source))
    else:
        img = Image.open(source)

    img = ImageOps.exif_transpose(img)
    if rotate_deg in (90, 180, 270):
        img = img.rotate(rotate_deg, expand=True)

    img = img.convert("L")
    strips = max(1, min(12, strips))
    target_total_width = strips * strip_width
    if img.width != target_total_width:
        scale = target_total_width / img.width
        target_height = max(1, round(img.height * scale))
        img = img.resize((target_total_width, target_height), Image.Resampling.LANCZOS)
    else:
        target_height = img.height

    if autocontrast:
        img = ImageOps.autocontrast(img, cutoff=1)

    if gamma != 1.0:
        inv_gamma = 1.0 / max(0.1, gamma)
        lut = [min(255, max(0, round(((i / 255.0) ** inv_gamma) * 255.0))) for i in range(256)]
        img = img.point(lut)

    if sharpen:
        img = img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=2))

    if dither_mode == "atkinson":
        bw = atkinson_dither(img)
    elif dither_mode == "floyd":
        bw = img.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    else:
        bw = img.convert("1", dither=Image.Dither.NONE)

    font_cut = load_font(["consola.ttf", "DejaVuSansMono.ttf", "arial.ttf"], 14)

    result: list[Image.Image] = []
    for i in range(strips):
        x0 = i * strip_width
        strip = bw.crop((x0, 0, x0 + strip_width, target_height))
        if markers:
            draw = ImageDraw.Draw(strip)
            draw.line([(0, 0), (12, 0)], fill=0, width=2)
            draw.line([(strip_width - 13, 0), (strip_width - 1, 0)], fill=0, width=2)
            draw.line([(0, target_height - 1), (12, target_height - 1)], fill=0, width=2)
            draw.line([(strip_width - 13, target_height - 1), (strip_width - 1, target_height - 1)], fill=0, width=2)
        if cut_labels:
            extra_h = 34
            labeled = Image.new("1", (strip_width, target_height + extra_h), 1)
            labeled.paste(strip, (0, 0))
            ld = ImageDraw.Draw(labeled)
            for dx in range(0, strip_width, 14):
                ld.line([(dx, target_height + 10), (dx + 7, target_height + 10)], fill=0, width=1)
            if label_prefix:
                lbl = f"{label_prefix} • PASEK {i + 1}/{strips}" if strips > 1 else label_prefix
            else:
                lbl = f"PASEK {i + 1}/{strips}"
            ld.text((strip_width // 2, target_height + 16), lbl[:44], fill=0, font=font_cut, anchor="ma")
            strip = labeled
        result.append(strip)

    return result


def build_funny_test_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    """Generate a 384px calibration & test ticket."""
    height = 360
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    font_big = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 26)
    font_med = load_font(["arial.ttf", "DejaVuSans.ttf"], 18)
    font_mono = load_font(["consola.ttf", "DejaVuSansMono.ttf"], 16)

    draw.rectangle([2, 2, width - 3, height - 3], outline=0, width=2)

    cat_lines = [
        r"   /\_/\   ",
        r"  ( o.o )  ",
        r"   > ^ <   ",
        r"  /|   |\  ",
    ]
    y = 14
    for line in cat_lines:
        draw.text((width // 2, y), line, fill=0, font=font_mono, anchor="ma")
        y += 20

    y += 10
    draw.text((width // 2, y), "FDT4-0 ZYJE!", fill=0, font=font_big, anchor="ma")
    y += 34
    draw.text((width // 2, y), "Oficjalny certyfikat", fill=0, font=font_med, anchor="ma")
    y += 24
    draw.text((width // 2, y), "druku termicznego z PC", fill=0, font=font_med, anchor="ma")
    y += 32

    draw.line([(16, y), (width - 16, y)], fill=0, width=2)
    y += 14

    draw.text((width // 2, y), "Kotek pilnuje Twojego", fill=0, font=font_med, anchor="ma")
    y += 22
    draw.text((width // 2, y), "papieru termicznego.", fill=0, font=font_med, anchor="ma")
    y += 24
    draw.text((width // 2, y), "Nie marnuj rolki! :)", fill=0, font=font_med, anchor="ma")
    y += 34

    draw.line([(0, y), (width - 1, y)], fill=0, width=1)
    for x in range(0, width, 48):
        draw.line([(x, y - 6), (x, y + 6)], fill=0, width=2)
    draw.text((width // 2, y + 10), f"<--- {width} px (1 pasek) --->", fill=0, font=font_mono, anchor="ma")

    return img.convert("1")


def build_margin_ruler_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    """Generate an edge-to-edge 0..383 px (48 mm) ruler to measure physical roll margins."""
    height = 250
    img = Image.new("1", (width, height), 1)
    draw = ImageDraw.Draw(img)

    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 16)
    font_small = load_font(["arial.ttf", "DejaVuSans.ttf"], 12)
    font_mono = load_font(["consola.ttf", "DejaVuSansMono.ttf"], 11)

    # Full-width vertical edge bars at x=0..1 and x=width-2..width-1
    draw.rectangle([0, 0, 1, height - 1], fill=0)
    draw.rectangle([width - 2, 0, width - 1, height - 1], fill=0)
    # Full-width top & bottom horizontal bars
    draw.rectangle([0, 0, width - 1, 2], fill=0)
    draw.rectangle([0, height - 3, width - 1, height - 1], fill=0)

    # Millimeter ruler at top (8 dots/mm = 48 mm total)
    draw.line([(0, 42), (width - 1, 42)], fill=0, width=2)
    for mm in range(0, 49):
        x = min(width - 1, round(mm * DOTS_PER_MM))
        tick_h = 18 if mm % 8 == 0 else (12 if mm % 4 == 0 else 6)
        draw.line([(x, 42 - tick_h), (x, 42)], fill=0, width=1 if mm % 8 else 2)
        if mm % 8 == 0:
            anchor = "la" if mm == 0 else ("ra" if mm == 48 else "ma")
            draw.text((x, 8), f"{mm}", fill=0, font=font_mono, anchor=anchor)

    draw.text((width // 2, 54), "TEST SZEROKOSCI: 0 - 384 px (48.0 mm)", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 78), "Rolka 51 mm -> margines fizyczny ok. 1.5 mm/strone", fill=0, font=font_small, anchor="ma")

    # Edge-to-edge zebra blocks to spot any 1-2px clipping
    for x in range(0, width, 4):
        if (x // 4) % 2 == 0:
            draw.rectangle([x, 102, min(width - 1, x + 3), 120], fill=0)

    # Center mark + left/right arrows
    draw.line([(width // 2, 126), (width // 2, 146)], fill=0, width=2)
    draw.line([(2, 136), (width - 3, 136)], fill=0, width=1)
    draw.text((8, 148), "<-- x=0", fill=0, font=font_mono)
    draw.text((width - 8, 148), f"x={width - 1} -->", fill=0, font=font_mono, anchor="ra")

    # Bottom mm ruler (mirrored)
    draw.line([(0, height - 42), (width - 1, height - 42)], fill=0, width=2)
    for mm in range(0, 49):
        x = min(width - 1, round(mm * DOTS_PER_MM))
        tick_h = 18 if mm % 8 == 0 else (12 if mm % 4 == 0 else 6)
        draw.line([(x, height - 42), (x, height - 42 + tick_h)], fill=0, width=1 if mm % 8 else 2)
        if mm % 8 == 0:
            anchor = "la" if mm == 0 else ("ra" if mm == 48 else "ma")
            draw.text((x, height - 18), f"{mm}", fill=0, font=font_mono, anchor=anchor)

    draw.text((width // 2, height - 64), "Zmierz linijka margines od krawedzi rolki", fill=0, font=font_small, anchor="ma")
    return img


def build_gradient_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    """Generate a diagnostic 0% -> 100% thermal coverage gradient & stepped density test."""
    font_title = load_font(["arialbd.ttf", "DejaVuSans-Bold.ttf"], 16)
    font_mono = load_font(["consola.ttf", "DejaVuSansMono.ttf"], 13)

    step_h = 28
    steps = list(range(0, 101, 10))  # 0%, 10%, ..., 100%
    ramp_h = 180
    stress_h = 64
    header_h = 46
    total_h = header_h + len(steps) * step_h + 24 + ramp_h + 24 + stress_h + 16

    gray = Image.new("L", (width, total_h), 255)
    draw = ImageDraw.Draw(gray)

    draw.text((width // 2, 8), "GRADIENT KRYCIA 0% -> 100%", fill=0, font=font_title, anchor="ma")
    draw.text((width // 2, 28), "Atkinson dithering • test wypalania", fill=0, font=font_mono, anchor="ma")

    # 1. Stepped density bars
    y = header_h
    for pct in steps:
        val = round(255 * (1.0 - pct / 100.0))
        draw.rectangle([8, y, width - 9, y + step_h - 3], fill=val, outline=0)
        y += step_h

    # 2. Smooth continuous ramp 0% -> 100%
    y += 10
    draw.text((width // 2, y - 16), "Plynny gradient 0% -> 100%", fill=0, font=font_mono, anchor="ma")
    for dy in range(ramp_h):
        val = round(255 * (1.0 - dy / max(1, ramp_h - 1)))
        draw.line([(8, y + dy), (width - 9, y + dy)], fill=val)
    draw.rectangle([8, y, width - 9, y + ramp_h - 1], outline=0, width=1)
    y += ramp_h + 18

    # Dither the whole grayscale canvas once
    bw = atkinson_dither(gray)
    bw_draw = ImageDraw.Draw(bw)

    # Re-stamp crisp text labels on stepped bars so they stay 100% legible
    y_lbl = header_h
    for pct in steps:
        bw_draw.rectangle([14, y_lbl + 4, 68, y_lbl + step_h - 7], fill=1, outline=0)
        bw_draw.text((41, y_lbl + 6), f"{pct}%", fill=0, font=font_mono, anchor="ma")
        y_lbl += step_h

    # 3. Fine checkerboard & line stress test
    y_stress = header_h + len(steps) * step_h + 24 + ramp_h + 24
    bw_draw.text((width // 2, y_stress - 16), "Test ostrosci: 1px / 2px / 4px", fill=0, font=font_mono, anchor="ma")
    third = (width - 16) // 3
    for idx, cell in enumerate((1, 2, 4)):
        x0 = 8 + idx * third
        x1 = x0 + third - 4
        for cy in range(y_stress, y_stress + stress_h, cell):
            for cx in range(x0, x1, cell):
                if ((cx // cell) + (cy // cell)) % 2 == 0:
                    bw_draw.rectangle([cx, cy, min(x1, cx + cell - 1), min(y_stress + stress_h - 1, cy + cell - 1)], fill=0)

    return bw
