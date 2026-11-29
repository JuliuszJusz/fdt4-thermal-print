# FDT4-0 / FDT4-1 Bluetooth Thermal Printer Toolkit (Windows + Python)

A lightweight Python toolkit for printing photos, multi-strip posters, and procedural graphics on **FDT4-0 / FDT4-1** mini Bluetooth thermal printers from Windows using **ESC/POS over Bluetooth Classic (SPP)**.

---

## 1. Hardware & Windows Bluetooth Discovery

- **Device identity:** Even when sold/labeled as **FDT4-1**, the printer pairs in Windows under the Bluetooth name **`FDT4-0`** and exposes both **Bluetooth Classic (SPP)** and **Bluetooth Low Energy (BLE)**.
- **Virtual COM port:** Pairing `FDT4-0` in Windows automatically creates an outgoing `Standard Serial over Bluetooth link` virtual COM port (e.g., `COM6`).
- **Why not `TiMini-Print`?** The open-source `Dejniel/TiMini-Print` Community CLI sees `FDT4-0` during `--scan -v`, but skips it (`no_supported_model`) because `FDT4-0` / WalkPrint-style models are not in its built-in Community catalog. Direct ESC/POS over the Windows Bluetooth SPP `COM` port works reliably without extra drivers.

### Finding Your COM Port on a New Windows PC

1. Pair the printer in **Windows Settings → Bluetooth & devices** (it will appear as `FDT4-0`).
2. Run this PowerShell command to find the assigned outgoing `COM` port:
   ```powershell
   Get-CimInstance Win32_SerialPort | Select-Object DeviceID, Name, PNPDeviceID
   ```
   Look for `Standard Serial over Bluetooth link (COMx)` whose `PNPDeviceID` contains your printer's Bluetooth MAC address (without colons, e.g., `26000104056A`).
3. Alternatively, open **Device Manager → Ports (COM & LPT)**.

---

## 2. Verified ESC/POS Protocol & Printer Quirks

Tested directly against `FDT4-0` over Bluetooth SPP (`9600` baud, 8N1):

| Feature | Command / Spec | Notes |
| --- | --- | --- |
| **Print width** | `384 px` (`48 bytes/row`) | ~48 mm printable width at **203 DPI** (8 dots/mm) |
| **Initialize** | `ESC @` (`0x1B 0x40`) | Sent at the start of each job |
| **Printer status** | `DLE EOT 1` (`0x10 0x04 0x01`) | Returns `0x1E` when ready |
| **Paper sensor** | `DLE EOT 4` (`0x10 0x04 0x04`) | Returns `0x12` when paper is loaded |
| **Raster graphics** | `GS v 0` (`0x1D 0x76 0x30 0x00 xL xH yL yH ...`) | 1-bit packed bitmap; bit `1` = black (burn), bit `0` = white |
| **Bottom tear margin** | **Blank `GS v 0` white rows** | **Quirk:** `FDT4-0` ignores standalone `ESC d n` (`0x1B 0x64 n`) for paper feed. Sending `0x00` raster rows advances the paper reliably (`24 rows` ≈ `3 mm` per feed unit; `DEFAULT_FEED = 4` → `96` rows ≈ `1.2 cm`). |

---

## 3. Communication & Print Optimization

### Bluetooth SPP Stability
- **Band splitting (`BAND_HEIGHT = 48` rows):** Sending large bitmaps in a single `GS v 0` payload can overflow the printer's small internal RAM buffer. Splitting into 48-row bands keeps memory usage tiny.
- **Chunked writes (`CHUNK_BYTES = 256`, `chunk_delay = 0.01 s`):** Prevents Bluetooth SPP buffer drops during long continuous prints (verified up to `384 × 12000 px` / `1.5 m`).
- **Generous write timeout (`write_timeout = 15 s`):** Thermal heads pause briefly to cool during long jobs; a 15 s timeout avoids spurious write errors.
- **Persistent serial handle for multi-strip posters:** Closing and immediately reopening `COMx` on Windows Bluetooth SPP triggers `OSError(22, 'The device is not connected.', 1167)`. Keeping a single `serial.Serial` connection open with a `2.0 s` pause between strips prevents both port-reopen errors and premature `ESC @` truncation of the previous strip.

### Image Quality Optimization (203 DPI, 1-bit)
- **Atkinson dithering (`--dither atkinson`, default):** Preserves highlights and midtones much better on thermal paper than thresholding or heavier error diffusion.
- **Thermal dot-gain compensation (`--gamma 1.25`, default):** Heated dots spread slightly on thermal paper; raising gamma to `1.25` brightens midtones so shadows do not crush into solid black blobs.
- **Pre-sharpening & contrast:** `UnsharpMask(radius=1.5, percent=135, threshold=2)` + `autocontrast(cutoff=1)` keep fine textures crisp.
- **Pure 1-bit line art / text:** Disable photo enhancements with `--no-dither --no-sharpen --no-autocontrast --gamma 1.0`.
- **Multi-strip poster scaling (`--strips N`):** Scales the image to `N × 384 px` width so complex photos get `N×` more physical dots across the image. Use `--rotate` for landscape photos so fewer seams are needed.

---

## 4. Quick Start on a New Computer

### Requirements
- Python 3.10+
- Install dependencies:
  ```powershell
  pip install -r requirements.txt
  ```

### Common Commands
Replace `COM6` with your assigned Bluetooth port if different (or edit `DEFAULT_PORT` in `poster_print.py`):

- **Calibration & test ticket:**
  ```powershell
  python poster_print.py --port COM6 --test
  ```
- **Print a photo as a 3-strip landscape poster (with alignment ticks & cut labels):**
  ```powershell
  python poster_print.py --port COM6 photo.jpg --strips 3 --rotate --markers --cut-labels --no-pause
  ```
- **Preview sliced strips as PNGs without printing:**
  ```powershell
  python poster_print.py photo.jpg --strips 3 --rotate --markers --cut-labels --preview preview_out
  ```
- **Resume a continuous poster print from strip 2:**
  ```powershell
  python poster_print.py --port COM6 photo.jpg --strips 3 --rotate --markers --cut-labels --no-pause --start-strip 2
  ```
- **Print pre-dithered 1-bit line art / pixel art:**
  ```powershell
  python poster_print.py --port COM6 image.png --no-dither --no-sharpen --no-autocontrast --gamma 1.0
  ```

---

## 5. Included Scripts

- `poster_print.py` — Main CLI tool for ESC/POS printing, Atkinson dithering, dot-gain gamma, and multi-strip poster slicing.
- `generate_subterranean.py` — Procedural 1.5 m (`384 × 12000 px`) subterranean cross-section scroll generator.
- `generate_comic.py` — 10-panel line-art comic strip generator (`384 px` wide).
- `print_treat.py` — Procedural solvable 23×19 maze generator.
- `print_chaos.py` — Wolfram Rule 30 cellular automaton generator.
- `print_fractal.py` — Mandelbrot Seahorse Valley zoom with Atkinson dithering.
- `print_waves.py` — Generative *Unknown Pleasures*-style pulsar ridge waveforms.
- `print_truchet.py` — 16×16 Truchet quarter-circle tiles pattern.
- `print_arcade.py` — Retro 8-bit space arcade scene.
- `print_receipt.py` / `print_thought.py` / `print_note2.py` — Decorative thermal receipt and note templates.
