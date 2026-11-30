# FDT4-0 / FDT4-1 Thermal Print Studio (Windows + Python)

[Polski](#polski) | [English](#english)

---

## Polski

Lokalna aplikacja webowa w Pythonie do drukowania na kieszonkowych drukarkach termicznych **FDT4-0 / FDT4-1** w systemie Windows przez **ESC/POS (Bluetooth Classic SPP)**.

### Funkcje
- **Harmonogram suplementów i leków (`supplement_renderer.py`):**
  - Edytor sekcji, pozycji, dawek, notatek oraz dni tygodnia (`zalecany` – pełna ramka, `opcjonalny` – ramka przerywana, `brak`).
  - Automatyczne podsumowanie ilości do spakowania na cały tydzień (*Pakiet na tydzień*), z możliwością dołączenia na dole wydruku lub wydrukowania jako osobna lista.
  - Eksport i import harmonogramu do pliku **JSON** oraz autozapis w przeglądarce (`localStorage`).
- **Zdjęcia i wielopaskowe panoramy (`printer.py`):**
  - Podział szerokich zdjęć/panoram na `1–12` pionowych pasków (`N × 384 px`).
  - Obrót (`0°/90°/180°/270°`), dithering (`Atkinson`, `Floyd-Steinberg`, `1-bit`), kompensacja rozlewania punktów (`gamma`), `UnsharpMask`, `autocontrast`, znaczniki wyrównania w rogach i linie cięcia z numeracją pasków.
  - Wznawianie druku od wybranego paska na jednym stałym połączeniu portu `COM`.
- **Notatki tekstowe (`note_renderer.py`):**
  - Wieloliniowe notatki z zawijaniem tekstu, wyborem czcionki, wyrównania, ramki, opcjonalną datą/godziną oraz automatyczną zamianą linii `[]` / `- []` / `[ ]` na checkboxy do odhaczania.
- **Diagnostyka i kalibracja (`printer.py`):**
  - Odczyt czujników ESC/POS przez SPP (`DLE EOT 1–4`, `GS I`) oraz skanowanie BLE (`bleak`).
  - Wydruki testowe: bilet kalibracyjny, linijka szerokości/marginesów (`0–384 px`) oraz gradient krycia `0%–100%`.

### Szybki start
1. Zainstaluj **Python 3.10+** oraz sparuj drukarkę `FDT4-0` w ustawieniach Bluetooth systemu Windows.
2. Zainstaluj zależności:
   ```powershell
   pip install -r requirements.txt
   ```
3. Uruchom aplikację (otworzy `http://127.0.0.1:8765` w przeglądarce):
   ```powershell
   python app.py
   ```
   Możesz też użyć skrótu `start_app.bat`.

### Wykrywanie portu COM i specyfika sprzętu
- Po sparowaniu `FDT4-0` Windows tworzy wirtualny port `Standard Serial over Bluetooth link (COMx)`. Aplikacja automatycznie wyróżnia wychodzący port Bluetooth (możesz też sprawdzić go w PowerShellu: `Get-CimInstance Win32_SerialPort | Select-Object DeviceID, Name, PNPDeviceID`).
- **Szerokość zadruku:** `384 px` (`48 bajtów/wiersz`). Na rolce `51 mm` realny obszar zadruku wynosi ok. `41 mm` (fizyczne marginesy ok. `5 mm` z każdej strony).
- **Wysuw papieru:** `FDT4-0` ignoruje standardowe `ESC d n`, dlatego wysuw realizowany jest pustymi wierszami rastra `GS v 0`.
- **Stabilność Bluetooth SPP:** podział na pasy `BAND_HEIGHT = 48`, paczki `CHUNK_BYTES = 256` (`0.01 s` opóźnienia) oraz stały uchwyt portu szeregowego między paskami panoramy zapobiegają przepełnieniu bufora i błędom ponownego otwarcia `COMx`.

---

## English

A local Python web application for printing on **FDT4-0 / FDT4-1** mini Bluetooth thermal printers on Windows using **ESC/POS over Bluetooth Classic (SPP)**.

### Features
- **Supplement & Medication Schedule (`supplement_renderer.py`):**
  - Interactive editor for sections, items, doses, notes, and weekday states (`required` solid box, `optional` dashed box, `off`).
  - Automatic weekly packing summary (*Pakiet na tydzień*) that can be appended to the schedule or printed as a standalone checklist.
  - **JSON Export / Import** and browser `localStorage` auto-save for easy sharing.
- **Photos & Multi-Strip Panoramas (`printer.py`):**
  - Slices wide images into `1–12` vertical strips (`N × 384 px`).
  - Rotation (`0°/90°/180°/270°`), dithering (`Atkinson`, `Floyd-Steinberg`, `none`), thermal dot-gain gamma, `UnsharpMask`, `autocontrast`, corner alignment ticks, and cut labels.
  - Resumable strip printing over a single persistent `COM` serial handle.
- **Text Notes (`note_renderer.py`):**
  - Multi-line wrapped text notes with selectable font sizes, alignment, frame styles, optional timestamp, and automatic `[]` / `- []` / `[ ]` printable checkboxes.
- **Diagnostics & Calibration (`printer.py`):**
  - ESC/POS SPP sensor probing (`DLE EOT 1–4`, `GS I`) and BLE scanning (`bleak`).
  - Calibration prints: test ticket, edge-to-edge `0–384 px` margin ruler, and `0%–100%` coverage gradient.

### Quick Start
1. Install **Python 3.10+** and pair `FDT4-0` in Windows Bluetooth settings.
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Start the web server (opens `http://127.0.0.1:8765`):
   ```powershell
   python app.py
   ```
   Or double-click `start_app.bat`.

### Hardware & Protocol Notes
- **Virtual COM port:** Pairing `FDT4-0` creates an outgoing `Standard Serial over Bluetooth link (COMx)`. You can also inspect ports via `Get-CimInstance Win32_SerialPort | Select-Object DeviceID, Name, PNPDeviceID`.
- **Print width:** `384 px` (`48 bytes/row`), using `GS v 0` 1-bit packed raster graphics (`1` = black, `0` = white).
- **Bottom paper feed:** `FDT4-0` ignores standalone `ESC d n`, so blank `GS v 0` raster rows are sent instead.
- **Bluetooth SPP stability:** `BAND_HEIGHT = 48` rows, `CHUNK_BYTES = 256` (`0.01 s` delay), `15 s` write timeout, and keeping one persistent serial handle across multi-strip prints prevent buffer overflows and Windows `COMx` reopen errors.
