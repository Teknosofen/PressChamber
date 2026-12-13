# PressChamber – notes for Claude

Sister project of SandelinsEarPressure (local: `C:\Users\tekno\VSC\SandelinsEarPressure`,
GitHub: <https://github.com/Teknosofen/SandelinEarPress>). Use it as the reference
implementation when in doubt.

## Working rules (from the user, always follow)

- **All code must be verbosely commented**: C++, JS, HTML, CSS, ini, Python, everything.
- **Commits**: git user is Teknosofen. End every commit message with these lines:

  ```
  Designed by Teknosofen, Co-authored by Claude.

  ```

  Commit and push (to `origin main`) only when the user asks.

## What it is

Records the pressure in a small pressure vessel and shows it live over a camera image.

- An Arduino Nano (CH340 clone) reads a Honeywell 40PC100G on A0. The sensor is analog,
  0–100 psi gauge, 0.5–4.5 V, and ratiometric with the 5 V supply.
- The Nano streams over USB serial at 115200 baud to a single-file web page (Chrome/Edge,
  Web Serial).
- The page overlays the pressure (number + scrolling trace) on the camera image, records video
  (MP4/WebM), takes PNG snapshots and exports CSV.

## Files

- `src/main.cpp`: Nano firmware, FW `presschamber-1.1.0`.
  - 50 Hz; each sample is the mean of 64 ADC conversions.
  - ADC reference = AVCC (ratiometric); AREF is not connected.
  - Pressure: P = (ratio − 0.1) / 0.8 × 689475.7 Pa; output in kPa, formatted with `dtostrf`
    (AVR `snprintf` has no `%f`).
  - Plausibility window 0.025–0.975; implausible readings are not sent (they show as a seq gap).
  - Deadline scheduler: late slots are skipped. LED toggles once per second.
  - No TX-buffer check: the status line is longer than the 64-byte AVR TX buffer, and the UART
    drains anyway.
  - **No simulator** (removed in 1.1.0 at the user's request, firmware and page): never add
    simulated data back. The status line always says `mode=sensor`.
- `platformio.ini`: a single env `nano_sensor` (= `default_envs`); board `nanoatmega328`
  (old bootloader).
- `web/press_chamber_recorder.html`: web app **v2.0.0** (2026-12-12), derived from the ear page.
  Reads protocol 3 (`$seq,ms,kPa,mV`, `@1`, `@2`, device states p/o2cell/s1/s2) and still protocol 2.
  - O2 strip under the pressure readouts; side panels O₂ cell (Calibrate in air, k = mV ÷
    (0.2095 × air pressure), stored as `_cal` in settings), Port 1 · Hummingbird (profiles:
    provisional Hummingbird / first stand-alone number / custom regex; re-decodes stored lines on
    change), Port 2 · FDO2 (status bits in words), Cross-checks (air: vs 0.2095 × absolute pressure).
  - Overlay O2 box. "Signals in the trace" tick boxes (trP, trCell, trS1, trS2) choose what the
    video trace and the session chart show; O2 signals with the same unit share one right-hand
    scale, each other unit gets its own (stepped inward); with pressure off, the first O2 scale
    draws the grid.
  - CSV gets O2 columns (slow values repeated, with age in ms). Storage key `pressChamber.v2`
    (falls back to v1 settings once). Tested headless with a fake protocol-3 port.
  - Works with O2 data only (v2 board without its pressure sensor): pill "O₂ only, pressure
    sensor not found", CSV rows = O2 reading times (metadata `rows`), markers/Clear enabled
    (`hasAnyData()`). Tested headless with the real board's FDO2-only line format.
  - Trace window 5/10/20/30/60/120/240 s (120 and 240 added on request).
  - The v1.1.0 notes below still apply.
  - Single **Mark event (M)** button: numbered markers Event 1, 2, …; markers carry
    `user:true` so the automatic "Source: …" markers are not numbered.
  - Units kPa/bar/mbar/psi/Pa/hPa/mmHg/cmH2O; `MIN_SPAN_PA` = 10 kPa for the auto range.
  - Auto-zero OFF by default (the vessel may already be pressurised when connecting);
    Z = zero now.
  - No camera auto-pick: the user chooses from the list, which fills on load if permission was
    already granted.
  - localStorage key `pressChamber.v1`; files are named `press_chamber_<stamp>.*`.
  - Y-axis labels too close to the top edge are skipped (fixes "300" overlapping "250").
- `docs/wiring.svg`: Nano pin 27 +5V → sensor Vs (100 nF at the sensor, optional 10 µF);
  sensor Vout → 1 kΩ → pin 19 A0, with 1 µF A0–GND; pin 29 GND → sensor GND.
  **The sensor pins are labelled by function only. The 40PC pin numbering has NOT been
  verified, so never state pin numbers without the Honeywell datasheet.**
- `README.md`: quick start, wiring, CH340 driver, bootloader, usage, protocol, specs,
  troubleshooting, documentation list.
- `docs/`: `User_Manual.docx`, `User_Guide_Slides.pptx`, `DESIGN.docx` (narrative, with
  figures), `DESIGN.md` (detailed reference), `diagrams/*.svg|.drawio` (system overview,
  firmware loop, web-app data flow; the .drawio files are the editable source).
- `docs/datasheets/`: TI ADS1115 (SBAS444E) and PyroScience FDO2 (v21) datasheets.
- `docs/DESIGN_ver2.docx` (built by `tools/docs/build_design_v2.py`; diagrams
  `docs/diagrams/system-overview-v2.svg` and `wiring-v2.svg`, hand-written SVG, no .drawio yet):
  **proposal, partly built** (FDO2 working on real hardware, 2026-12-12). The user wants BOTH serial O2 sensors usable at the same time, so v2
  uses a **LilyGo T-Display S3 (ESP32-S3)** with the AllFlusher pin map
  (github.com/Teknosofen/AllFlusher, `firmware/display/include/PinConfig.h`):
  - I2C bus 0 on GPIO43/44 and bus 1 on GPIO10/11, carrying:
    - ADS1115 (0x48): galvanic O2 cell, ±0.256 V, 64 SPS, config 0x0A63;
    - vessel pressure: Honeywell **ABPMANV150PG2A3** (0–150 psi gauge, 14-bit, 3.3 V, I2C 0x28),
      the AllFlusher supply-pressure sensor, on I2C bus 1 (Wire1, GPIO10/11, own 4.7 kΩ pull-ups),
      soldered to the header pins (the user has no JST cable); reuse `readABPPressure()`. It
      replaces the 40PC100G in v2 (an earlier draft had an ADS1115 #2 with dividers; dropped).
  - Serial1 GPIO17/18: Hummingbird (5 V UART, 19200 8N1) through a BSS138 level shifter. The
    user will supply its full spec later.
  - Serial2 GPIO12/13: PyroScience FDO2. Its UART is 3.0 V, **max 3.3 V (not 5 V tolerant)**.
    Reuse the AllFlusher `FDO2_Sensor` driver unchanged; 1 kΩ in the line to the FDO2 RX.
    The driver is now in `src/esp32/FDO2_Sensor.h/.cpp`, copied from ParallelMixer (commit e878604;
    AllFlusher has the same driver). Comments added plus two fixes (#ERRO decoded via handleErrorAnswer; real 100 ms gap timeout in waitForResponse) that the user will copy back; otherwise keep the code in step
    with ParallelMixer/AllFlusher. The AllFlusher GitHub repo is not publicly readable.
  - Protocol 3: `$seq,ms,kPa,mV`, `@1,seq,text` (Hummingbird raw text), `@2,seq,…` (decoded FDO2).
  - Firmware `src/esp32/main.cpp` = recorder **presschamber-2.0.0** (env `t_display_s3`): **20 Hz**
    slots (user: 50 Hz not needed; `rate=` follows SLOT_MS), `$` lines whenever the ABP or the cell
    has a value, the other field EMPTY (e.g. `$101,5250,,0.320*31`; the page stores NaN pressure),
    `-DCORE_DEBUG_LEVEL=0` keeps core `[E]` logs out of the stream, `# stats` and `# i2c0`
    comment lines once per second (I2C error codes, longest read). 2026-12-13: bus 0 (ADS1115)
    gave timeouts (code 5) that block ~50 ms each whatever `setTimeOut` says (5 ms made every
    read fail): an unstable breadboard, the user is moving to veroboard. The user set bus 0 back
    to 400 kHz and removed the immediate retry; ask before changing that.
    Colours are the same on the display and in the page (`CH`, `PRESSURE_OV/SS`): pressure white,
    O2 cell green, FDO2 orange-yellow #FFB400, Hummingbird yellow. `@` lines carry the newest slot's seq, FDO2
    `#MRAW` every 200 ms = **5 Hz** (user's choice; measured round trip 163-169 ms, ~120 ms of it the
    sensor's own measurement, so ~6 Hz is the FDO2's maximum; #BCST is no faster and writes flash), status line every 1 s with none/ok/lost states,
    I2C devices re-probed every 1 s (ping before read, so no `[E] Wire.cpp` noise in the stream).
    Display: FDO2 status text after the RH value (user's request: saves a line).
    **Tested on hardware with only the FDO2 connected** (2026-12-12): @2 ~2/s, all checksums OK,
    room air 210.9 hPa pO2 at 1005.7 mbar. FDO2 answers `#VERS 8 1 341 15`.
  - Bring-up test = env `t_display_s3_hwtest` (`src/esp32_hwtest/main.cpp`, includes
    PinConfig.h via `-I src/esp32`): I2C scans, raw serial bytes in hex, and a start-up check of
    the FDO2 TX idle level with pull-downs (found a power/wiring fault: both pins low).
  - `wiring-v2.svg` shows the T-Display S3 from the **display side** (user's request): P1 on the
    left (GND, GND, 43, 44, 18, 17, 21, 16, NC, GND, GND, 3V), P2 on the right (3V, 1, 2, 3, 10,
    11, 12, 13, NC, NC, GND, 5V). LilyGo's pinout picture shows the BACK (mirror image).
  - ADC board: Adafruit ADS1115, product 1085 (STEMMA QT version). ADDR is soldered to GND (0x48).
  - When editing the SVGs: Edge collapses leading spaces in `<text>`, so indent with x instead.
- `tools/slides/` (inject.js, capture.js, crop.py, build_deck.py) and `tools/docs/` (docxkit.py,
  build_manual.py, build_design.py) generate the docs; the pipeline is in the README. Edit the
  scripts, never the generated .docx/.pptx. `shots/` and `build/` are git-ignored.
  Validate .docx after building; the Word COM step fills in the TOC and writes a PDF to
  `tools/docs/build/`.

## Serial protocol 2 (identical to the sister project)

```
$<seq>,<ms>,<kPa 2 decimals>*<CS>
# fw=presschamber-1.1.0 proto=2 mode=sensor unit=kPa rate=50 sensor=40PC100G*<CS>
```

CS = XOR of the chars between the first char and `*`, as two hex digits. The status line comes
once per second. The page:

- stores data only after the first status line, and ignores the first 0.5 s after connect;
- sets "Sensor sends" from `unit=`;
- counts rejected lines and missing samples (gaps in seq);
- ignores `mode=` (always `sensor`); there are no SIMULATED warnings or `simulated_data` CSV field.

## Status (2026-12-11)

- `nano_sensor` builds (RAM ~17 %, flash ~23 %).
- The page was tested end to end in headless Edge with a fake Web Serial port and a fake camera
  (both injected via the DevTools protocol): 50 Hz, 0 rejected, 0 missing; markers and recording work.
- **Tested on real hardware** (Nano + 40PC100G, 1.1.0): the user confirmed on 2026-12-11 that it
  works as specified.

## Environment gotchas (Windows 11)

- The Nano's COM port moves around (it has been COM8 and COM9); check with pyserial's
  `serial.tools.list_ports`. Opening it fails with PermissionError if the web page or the Serial
  Monitor holds the port: ask the user to close it, never force it.
- When reading serial in Python, use `readline()` in a loop with an overall timeout. Do not use
  `readlines()`: it never returns on a continuous stream.
- `pio` is at `~/.platformio/penv/Scripts/pio.exe` (not on PATH).
- Bootloader: the user's Nano has the OLD bootloader (confirmed 2026-12-11), so keep
  `board = nanoatmega328` (uploads at 57600 baud). `nanoatmega328new` (Optiboot, 115200) is only
  for other boards. A mismatch gives avrdude "not in sync: resp=0x00" / "programmer is not
  responding". Other upload failures: port held by the page or Serial Monitor; no COM port
  (CH340 driver or a charge-only cable).
- The `gh` CLI is NOT installed, and using the stored git credential for GitHub API calls is
  blocked. Use plain `git push`/`pull`; ask the user to create new repos on github.com.
- Word/PowerPoint COM automation works via `powershell.exe` called from Bash. Edge headless is at
  `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`; use it for screenshots and
  SVG → PNG (`--screenshot`, `--window-size`).
- For screenshot tests, see `SandelinsEarPressure/tools/slides` (`inject.js` fakes the serial
  port and camera; `capture.js` drives the page). It can be adapted for this page: storage key,
  kPa status line, `btnMark` instead of the `data-mark` buttons.

## Possible next steps (ask the user which)

1. Keep the docs in step: after changing the page, re-run the slide/docs pipeline (all docs are
   regenerated for 1.1.0: end-user order, no simulator).
2. Port anything new back to the ear page if it applies there.
