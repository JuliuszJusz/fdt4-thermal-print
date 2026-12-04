"""Local web application server for FDT4-0 / FDT4-1 thermal printer."""

from __future__ import annotations

import argparse
import base64
import io
import json
import mimetypes
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PIL import Image

from life_renderer import get_countries, render_life_image
from movie_renderer import render_movie_souvenir
from note_renderer import render_note_image
from printer import (
    DEFAULT_FEED,
    DEFAULT_PORT,
    DOTS_PER_MM,
    apply_calibration,
    build_funny_test_image,
    build_gradient_image,
    build_margin_ruler_image,
    check_printer_status,
    image_to_escpos_bands,
    list_serial_ports,
    prepare_poster_strips,
    print_strips,
    run_ble_diagnostics,
    run_spp_diagnostics,
    send_escpos,
)
from supplement_renderer import (
    calculate_packing_summary,
    get_default_schedule,
    render_packing_ticket,
    render_schedule_image,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _img_to_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _b64_to_bytes(data_url: str) -> bytes:
    if "," in data_url:
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    return base64.b64decode(b64)


def _apply_cal(img: Image.Image, body: dict[str, Any]) -> Image.Image:
    cal = body.get("calibration") or {}
    return apply_calibration(
        img,
        margin_left_px=int(cal.get("margin_left_px", 0) or 0),
        margin_right_px=int(cal.get("margin_right_px", 0) or 0),
    )


class FDT4RequestHandler(BaseHTTPRequestHandler):
    """Serve static frontend and JSON API endpoints."""

    server_version = "FDT4ThermalApp/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output clean
        return

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]

        if path == "/api/ports":
            try:
                self._send_json({"ports": list_serial_ports(), "default_port": DEFAULT_PORT})
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if path == "/api/schedule/default":
            self._send_json({"schedule": get_default_schedule()})
            return

        if path == "/api/life/countries":
            self._send_json({"countries": get_countries()})
            return

        # Static file serving
        rel = "index.html" if path == "/" else path.lstrip("/")
        target = (STATIC_DIR / rel).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        mime, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json({"error": f"Nieprawidłowy JSON: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            if path == "/api/printer/status":
                port = str(body.get("port") or DEFAULT_PORT)
                self._send_json(check_printer_status(port))
                return

            if path == "/api/printer/test":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                preview_only = bool(body.get("preview_only", False))
                img = build_funny_test_image()
                if preview_only:
                    self._send_json({
                        "image_b64": _img_to_b64(img),
                        "width": img.width,
                        "height": img.height,
                        "length_cm": round(img.height / DOTS_PER_MM / 10.0, 1),
                    })
                    return
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed)
                self._send_json({"ok": True, "message": f"Wydrukowano bilet testowy na {port}."})
                return

            if path == "/api/schedule/preview":
                schedule = body.get("schedule") or get_default_schedule()
                mode = body.get("mode", "full")
                img = _apply_cal(render_packing_ticket(schedule) if mode == "packing" else render_schedule_image(schedule), body)
                self._send_json({
                    "image_b64": _img_to_b64(img),
                    "width": img.width,
                    "height": img.height,
                    "length_cm": round(img.height / DOTS_PER_MM / 10.0, 1),
                    "packing_summary": calculate_packing_summary(schedule),
                })
                return

            if path == "/api/schedule/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                schedule = body.get("schedule") or get_default_schedule()
                mode = body.get("mode", "full")
                img = _apply_cal(render_packing_ticket(schedule) if mode == "packing" else render_schedule_image(schedule), body)
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "message": f"Wydrukowano ({img.width}×{img.height} px, ~{round(img.height / DOTS_PER_MM / 10.0, 1)} cm) na {port}.",
                })
                return

            if path == "/api/poster/preview":
                raw = _b64_to_bytes(str(body.get("image_b64") or ""))
                strips_n = int(body.get("strips", 1))
                rotate_deg = int(body.get("rotate_deg", 0))
                dither = str(body.get("dither", "atkinson"))
                gamma = float(body.get("gamma", 1.25))
                sharpen = bool(body.get("sharpen", True))
                autocontrast = bool(body.get("autocontrast", True))
                markers = bool(body.get("markers", False))
                cut_labels = bool(body.get("cut_labels", False))
                label_prefix = str(body.get("label_prefix") or "")

                strip_imgs = prepare_poster_strips(
                    raw,
                    strips=strips_n,
                    dither_mode=dither,
                    rotate_deg=rotate_deg,
                    markers=markers,
                    gamma=gamma,
                    sharpen=sharpen,
                    autocontrast=autocontrast,
                    cut_labels=cut_labels,
                    label_prefix=label_prefix,
                )
                out_strips = []
                for idx, s in enumerate(strip_imgs, start=1):
                    out_strips.append({
                        "index": idx,
                        "image_b64": _img_to_b64(s),
                        "width": s.width,
                        "height": s.height,
                        "length_cm": round(s.height / DOTS_PER_MM / 10.0, 1),
                    })
                self._send_json({
                    "strips": out_strips,
                    "total_width": sum(s.width for s in strip_imgs),
                    "height": strip_imgs[0].height if strip_imgs else 0,
                })
                return

            if path == "/api/poster/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                start_strip = int(body.get("start_strip", 1))
                raw = _b64_to_bytes(str(body.get("image_b64") or ""))
                strips_n = int(body.get("strips", 1))
                rotate_deg = int(body.get("rotate_deg", 0))
                dither = str(body.get("dither", "atkinson"))
                gamma = float(body.get("gamma", 1.25))
                sharpen = bool(body.get("sharpen", True))
                autocontrast = bool(body.get("autocontrast", True))
                markers = bool(body.get("markers", False))
                cut_labels = bool(body.get("cut_labels", False))
                label_prefix = str(body.get("label_prefix") or "")

                strip_imgs = prepare_poster_strips(
                    raw,
                    strips=strips_n,
                    dither_mode=dither,
                    rotate_deg=rotate_deg,
                    markers=markers,
                    gamma=gamma,
                    sharpen=sharpen,
                    autocontrast=autocontrast,
                    cut_labels=cut_labels,
                    label_prefix=label_prefix,
                )
                printed = print_strips(port, strip_imgs, start_strip=start_strip, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "message": f"Wydrukowano {printed} pasków (od {start_strip}/{len(strip_imgs)}) na {port}.",
                })
                return

            if path == "/api/poster/queue/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                start_strip = int(body.get("start_strip", 1))
                queue_items = body.get("items") or []
                if not isinstance(queue_items, list) or not queue_items:
                    self._send_json({"error": "Kolejka wydruku jest pusta."}, HTTPStatus.BAD_REQUEST)
                    return

                all_strips: list[Image.Image] = []
                for idx_item, item in enumerate(queue_items, start=1):
                    raw = _b64_to_bytes(str(item.get("image_b64") or ""))
                    strips_n = int(item.get("strips", 1))
                    rotate_deg = int(item.get("rotate_deg", 0))
                    dither = str(item.get("dither", "atkinson"))
                    gamma = float(item.get("gamma", 1.25))
                    sharpen = bool(item.get("sharpen", True))
                    autocontrast = bool(item.get("autocontrast", True))
                    markers = bool(item.get("markers", False))
                    cut_labels = bool(item.get("cut_labels", False))
                    item_name = str(item.get("name") or f"Plik {idx_item}")
                    label_prefix = str(item.get("label_prefix") or f"#{idx_item} {item_name[:16]}")

                    item_strips = prepare_poster_strips(
                        raw,
                        strips=strips_n,
                        dither_mode=dither,
                        rotate_deg=rotate_deg,
                        markers=markers,
                        gamma=gamma,
                        sharpen=sharpen,
                        autocontrast=autocontrast,
                        cut_labels=cut_labels,
                        label_prefix=label_prefix,
                    )
                    all_strips.extend(item_strips)

                if not all_strips:
                    self._send_json({"error": "Brak pasków do wydrukowania."}, HTTPStatus.BAD_REQUEST)
                    return

                printed = print_strips(port, all_strips, start_strip=start_strip, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "printed": printed,
                    "total_strips": len(all_strips),
                    "message": (
                        f"Wydrukowano {printed} pasków z kolejki "
                        f"({len(queue_items)} plików, od {start_strip}/{len(all_strips)}) na {port}."
                    ),
                })
                return

            if path == "/api/movie/preview":
                movie = body.get("movie") or {}
                raw_img, stats = render_movie_souvenir(movie)
                is_horiz = stats.get("orientation") == "horizontal"
                if is_horiz:
                    print_img = _apply_cal(raw_img.transpose(Image.Transpose.ROTATE_270), body)
                    preview_img = print_img.transpose(Image.Transpose.ROTATE_90)
                else:
                    print_img = _apply_cal(raw_img, body)
                    preview_img = print_img
                self._send_json({
                    "image_b64": _img_to_b64(preview_img),
                    "width": preview_img.width,
                    "height": preview_img.height,
                    "print_width": print_img.width,
                    "print_height": print_img.height,
                    "orientation": stats.get("orientation", "horizontal"),
                    "flow_direction": stats.get("flow_direction", "ltr"),
                    "length_cm": round(print_img.height / DOTS_PER_MM / 10.0, 1),
                    "mosaic_length_cm": stats["mosaic_length_cm"],
                    "columns": stats["columns"],
                    "rows": stats["rows"],
                    "thumb_width": stats["thumb_width"],
                    "thumb_height": stats["thumb_height"],
                    "frames_used": stats["frames_used"],
                })
                return

            if path == "/api/movie/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                movie = body.get("movie") or {}
                raw_img, stats = render_movie_souvenir(movie)
                oriented = raw_img.transpose(Image.Transpose.ROTATE_270) if stats.get("orientation") == "horizontal" else raw_img
                img = _apply_cal(oriented, body)
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "message": (
                        f"Wydrukowano pamiątkę filmową ({img.width}×{img.height} px, "
                        f"~{round(img.height / DOTS_PER_MM / 10.0, 1)} cm, "
                        f"{stats['frames_used']} klatek) na {port}."
                    ),
                })
                return

            if path == "/api/note/preview":
                note = body.get("note") or {}
                img = _apply_cal(render_note_image(note), body)
                self._send_json({
                    "image_b64": _img_to_b64(img),
                    "width": img.width,
                    "height": img.height,
                    "length_cm": round(img.height / DOTS_PER_MM / 10.0, 1),
                })
                return

            if path == "/api/note/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                note = body.get("note") or {}
                img = _apply_cal(render_note_image(note), body)
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "message": f"Wydrukowano notatkę ({img.width}×{img.height} px, ~{round(img.height / DOTS_PER_MM / 10.0, 1)} cm) na {port}.",
                })
                return

            if path == "/api/life/preview":
                life = body.get("life") or {}
                img = _apply_cal(render_life_image(life), body)
                self._send_json({
                    "image_b64": _img_to_b64(img),
                    "width": img.width,
                    "height": img.height,
                    "length_cm": round(img.height / DOTS_PER_MM / 10.0, 1),
                })
                return

            if path == "/api/life/print":
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                life = body.get("life") or {}
                img = _apply_cal(render_life_image(life), body)
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed)
                self._send_json({
                    "ok": True,
                    "message": f"Wydrukowano linię życia ({img.width}×{img.height} px, ~{round(img.height / DOTS_PER_MM / 10.0, 1)} cm) na {port}.",
                })
                return

            if path == "/api/diagnostics/spp":
                port = str(body.get("port") or DEFAULT_PORT)
                self._send_json(run_spp_diagnostics(port))
                return

            if path == "/api/diagnostics/ble":
                name_filter = str(body.get("name_filter") or "FDT4")
                self._send_json(run_ble_diagnostics(name_filter=name_filter))
                return

            if path in ("/api/diagnostics/ruler", "/api/diagnostics/gradient"):
                port = str(body.get("port") or DEFAULT_PORT)
                feed = int(body.get("feed", DEFAULT_FEED))
                preview_only = bool(body.get("preview_only", False))
                heat = body.get("heat_params")
                heat_tuple = (
                    (int(heat[0]), int(heat[1]), int(heat[2]))
                    if isinstance(heat, list) and len(heat) == 3
                    else None
                )
                img = build_margin_ruler_image() if path.endswith("/ruler") else build_gradient_image()
                if preview_only:
                    self._send_json({
                        "image_b64": _img_to_b64(img),
                        "width": img.width,
                        "height": img.height,
                        "length_cm": round(img.height / DOTS_PER_MM / 10.0, 1),
                    })
                    return
                bands = image_to_escpos_bands(img)
                send_escpos(port, bands, feed_lines=feed, heat_params=heat_tuple)
                label = "linijkę marginesów" if path.endswith("/ruler") else "gradient krycia 0-100%"
                self._send_json({"ok": True, "message": f"Wydrukowano {label} na {port}."})
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint")
        except Exception as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> None:
    parser = argparse.ArgumentParser(description="FDT4-0 / FDT4-1 Thermal Printer Studio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), FDT4RequestHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"FDT4 Thermal Print Studio działa pod adresem: {url}")
    print("Naciśnij Ctrl+C, aby zatrzymać serwer.")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nZatrzymywanie serwera...")
        server.server_close()


if __name__ == "__main__":
    main()
