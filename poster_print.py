"""ESC/POS thermal printer utility & multi-strip poster printer for FDT4-0 (COM6)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import serial
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

DEFAULT_PORT = "COM6"
DEFAULT_WIDTH = 384  # Standard 57/58mm thermal head width in dots (48 bytes/row)
DEFAULT_FEED = 4     # Blank lines fed after each job/strip (~1.2 cm) for clean tearing
BAND_HEIGHT = 48     # Rows per GS v 0 command to avoid overflowing small printer RAM
CHUNK_BYTES = 256    # Serial write chunk size for Bluetooth SPP stability


def image_to_escpos_bands(img: Image.Image, band_height: int = BAND_HEIGHT) -> list[bytes]:
    """Convert a 1-bit PIL Image (mode '1') into a list of ESC/POS GS v 0 raster commands."""
    if img.mode != "1":
        img = img.convert("1")

    width, height = img.size
    # Pad width to a multiple of 8
    width_bytes = (width + 7) // 8
    padded_width = width_bytes * 8
    if padded_width != width:
        padded = Image.new("1", (padded_width, height), 1)  # 1 = white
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


def send_escpos_on_port(ser: serial.Serial, payloads: list[bytes], feed_lines: int = 4, chunk_delay: float = 0.01) -> None:
    """Send ESC/POS init, raster bands, and blank raster paper feed on an already-open serial port."""
    ser.write(b"\x1B\x40")
    ser.flush()
    time.sleep(0.05)

    for cmd in payloads:
        for i in range(0, len(cmd), CHUNK_BYTES):
            ser.write(cmd[i : i + CHUNK_BYTES])
            ser.flush()
            time.sleep(chunk_delay)
        time.sleep(0.03)

    if feed_lines > 0:
        # Use blank GS v 0 raster rows (~24 rows = ~3 mm per line) since FDT4-0 ignores standalone ESC d
        total_blank_rows = min(feed_lines * 24, 480)
        width_bytes = DEFAULT_WIDTH // 8
        for y0 in range(0, total_blank_rows, BAND_HEIGHT):
            rows = min(BAND_HEIGHT, total_blank_rows - y0)
            blank_cmd = bytes([0x1D, 0x76, 0x30, 0x00, width_bytes & 0xFF, (width_bytes >> 8) & 0xFF, rows & 0xFF, (rows >> 8) & 0xFF]) + (b"\x00" * (width_bytes * rows))
            for i in range(0, len(blank_cmd), CHUNK_BYTES):
                ser.write(blank_cmd[i : i + CHUNK_BYTES])
                ser.flush()
                time.sleep(chunk_delay)
            time.sleep(0.03)


def send_escpos(port_name: str, payloads: list[bytes], feed_lines: int = 4, chunk_delay: float = 0.01) -> None:
    """Send ESC/POS init, raster bands, and paper feed over a serial port."""
    with serial.Serial(port_name, baudrate=9600, timeout=2, write_timeout=15) as ser:
        send_escpos_on_port(ser, payloads, feed_lines=feed_lines, chunk_delay=chunk_delay)


def build_funny_test_image(width: int = DEFAULT_WIDTH) -> Image.Image:
    """Generate a funny 384px test & calibration image."""
    height = 360
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    try:
        font_big = ImageFont.truetype("arialbd.ttf", 26)
        font_med = ImageFont.truetype("arial.ttf", 18)
        font_mono = ImageFont.truetype("consola.ttf", 16)
    except OSError:
        font_big = ImageFont.load_default()
        font_med = ImageFont.load_default()
        font_mono = ImageFont.load_default()

    # Outer border
    draw.rectangle([2, 2, width - 3, height - 3], outline=0, width=2)

    # Funny cat ASCII art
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

    # Divider
    draw.line([(16, y), (width - 16, y)], fill=0, width=2)
    y += 14

    draw.text((width // 2, y), "Kotek pilnuje Twojego", fill=0, font=font_med, anchor="ma")
    y += 22
    draw.text((width // 2, y), "papieru termicznego.", fill=0, font=font_med, anchor="ma")
    y += 24
    draw.text((width // 2, y), "Nie marnuj rolki! :)", fill=0, font=font_med, anchor="ma")
    y += 34

    # Width calibration bar
    draw.line([(0, y), (width - 1, y)], fill=0, width=1)
    for x in range(0, width, 48):
        draw.line([(x, y - 6), (x, y + 6)], fill=0, width=2)
    draw.text((width // 2, y + 10), f"<--- {width} px (1 pasek) --->", fill=0, font=font_mono, anchor="ma")

    return img.convert("1")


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


def prepare_poster_strips(
    image_path: Path,
    strips: int,
    strip_width: int = DEFAULT_WIDTH,
    dither_mode: str = "atkinson",
    rotate: bool = False,
    markers: bool = False,
    gamma: float = 1.25,
    sharpen: bool = True,
    autocontrast: bool = True,
    cut_labels: bool = False,
) -> list[Image.Image]:
    """Load an image, enhance for thermal paper, dither, and slice vertically."""
    img = Image.open(image_path)
    img = ImageOps.exif_transpose(img)
    if rotate:
        img = img.rotate(90, expand=True)

    img = img.convert("L")
    target_total_width = strips * strip_width
    scale = target_total_width / img.width
    target_height = max(1, round(img.height * scale))
    img = img.resize((target_total_width, target_height), Image.Resampling.LANCZOS)

    if autocontrast:
        img = ImageOps.autocontrast(img, cutoff=1)

    if gamma != 1.0:
        inv_gamma = 1.0 / gamma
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

    try:
        font_cut = ImageFont.truetype("consola.ttf", 14)
    except OSError:
        font_cut = ImageFont.load_default()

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
            ld.text((strip_width // 2, target_height + 16), f"PASEK {i + 1}/{strips}", fill=0, font=font_cut, anchor="ma")
            strip = labeled
        result.append(strip)

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Print test graphics or multi-strip posters on FDT4-0 via ESC/POS.")
    parser.add_argument("image", nargs="?", type=Path, help="Path to image (PNG/JPG/BMP/WEBP)")
    parser.add_argument("--port", default=DEFAULT_PORT, help=f"Serial port (default: {DEFAULT_PORT})")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help=f"Head width in pixels (default: {DEFAULT_WIDTH})")
    parser.add_argument("--strips", type=int, default=1, help="Number of adjacent vertical strips for poster (default: 1)")
    parser.add_argument("--rotate", action="store_true", help="Rotate image 90 degrees before slicing")
    parser.add_argument("--dither", choices=["atkinson", "floyd", "none"], default="atkinson", help="Dithering algorithm (default: atkinson)")
    parser.add_argument("--no-dither", action="store_true", help="Alias for --dither none")
    parser.add_argument("--gamma", type=float, default=1.25, help="Gamma correction for thermal dot gain (default: 1.25)")
    parser.add_argument("--no-sharpen", action="store_true", help="Disable unsharp mask sharpening")
    parser.add_argument("--no-autocontrast", action="store_true", help="Disable auto-contrast")
    parser.add_argument("--markers", action="store_true", help="Add small corner alignment ticks on each strip")
    parser.add_argument("--cut-labels", action="store_true", help="Add dashed cut line and strip index below each strip")
    parser.add_argument("--start-strip", type=int, default=1, help="1-based strip index to start printing from (default: 1)")
    parser.add_argument("--feed", type=int, default=DEFAULT_FEED, help=f"Blank lines to feed after each strip/job (default: {DEFAULT_FEED})")
    parser.add_argument("--no-pause", action="store_true", help="Do not wait for Enter between strips")
    parser.add_argument("--preview", type=Path, help="Save sliced strips to this directory instead of printing")
    parser.add_argument("--test", action="store_true", help="Print a funny calibration/test ticket")

    args = parser.parse_args()

    if args.test:
        test_img = build_funny_test_image(args.width)
        if args.preview:
            args.preview.mkdir(parents=True, exist_ok=True)
            out = args.preview / "test_ticket.png"
            test_img.save(out)
            print(f"Saved preview: {out}")
            return 0
        bands = image_to_escpos_bands(test_img)
        print(f"Sending funny test print ({test_img.width}x{test_img.height} px) to {args.port}...")
        send_escpos(args.port, bands, feed_lines=args.feed)
        print("Done!")
        return 0

    if not args.image:
        parser.print_help()
        return 1

    if not args.image.is_file():
        print(f"Error: file not found: {args.image}", file=sys.stderr)
        return 1

    dither_mode = "none" if args.no_dither else args.dither
    strips = prepare_poster_strips(
        args.image,
        strips=max(1, args.strips),
        strip_width=args.width,
        dither_mode=dither_mode,
        rotate=args.rotate,
        markers=args.markers,
        gamma=args.gamma,
        sharpen=not args.no_sharpen,
        autocontrast=not args.no_autocontrast,
        cut_labels=args.cut_labels,
    )

    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        for idx, strip in enumerate(strips, start=1):
            out = args.preview / f"strip_{idx:02d}_of_{len(strips):02d}.png"
            strip.save(out)
            print(f"Saved preview: {out} ({strip.width}x{strip.height})")
        return 0

    start_idx = max(1, args.start_strip)
    if args.no_pause:
        with serial.Serial(args.port, baudrate=9600, timeout=2, write_timeout=5) as ser:
            for idx in range(start_idx, len(strips) + 1):
                strip = strips[idx - 1]
                print(f"Printing strip {idx}/{len(strips)} ({strip.width}x{strip.height} px) on {args.port}...")
                bands = image_to_escpos_bands(strip)
                send_escpos_on_port(ser, bands, feed_lines=args.feed)
                if idx < len(strips):
                    time.sleep(2.0)
    else:
        for idx in range(start_idx, len(strips) + 1):
            strip = strips[idx - 1]
            print(f"Printing strip {idx}/{len(strips)} ({strip.width}x{strip.height} px) on {args.port}...")
            bands = image_to_escpos_bands(strip)
            send_escpos(args.port, bands, feed_lines=args.feed)
            if idx < len(strips):
                input(f"Pasek {idx}/{len(strips)} wydrukowany. Oderwij go i nacisnij Enter, aby drukowac kolejny...")

    print("All strips printed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
