# =============================================================================
# build_design.py - builds docs/DESIGN.docx (readable design description)
# =============================================================================
#
# usage (from the repository root):
#     python tools/slides/crop.py                # makes tools/slides/shots/wiring.png
#     python tools/docs/build_design.py
#
# docs/DESIGN.md is the detailed technical reference (function names, all
# tables). This script builds a shorter, narrative Word version of the same
# design for readers who want the "what and why" with pictures: it explains
# the system, the firmware and the web app, and records the design decisions
# and the known limitations.
#
# The three diagrams are rendered here from docs/diagrams/*.svg to PNG with
# headless Edge (2x resolution) into tools/docs/build/ (git-ignored), so the
# document always shows the current diagrams. Edit the diagrams in draw.io
# (docs/diagrams/*.drawio), export them as SVG, then re-run this script.
#
# All text lives in this file: edit it here and re-run, rather than editing
# the .docx by hand (hand edits are lost on the next build). The table of
# contents and page numbers are filled in by Word at the end
# (docxkit.update_fields_with_word), which also writes a PDF for checking.
#
# Needs python-docx (pip install python-docx); Edge for the diagrams; Word
# for the field update.
# =============================================================================

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # find docxkit next to this script
from docxkit import (TEAL, MUTED, new_document, para, heading, page_break, numbered, bullets,
                     callout, table, figure, toc, footer, update_fields_with_word)

ROOT = Path(__file__).resolve().parents[2]                 # repository root
DIAGRAMS = ROOT / 'docs' / 'diagrams'                      # SVG + draw.io sources
SHOTS = ROOT / 'tools' / 'slides' / 'shots'                # wiring.png comes from crop.py
BUILD = Path(__file__).resolve().parent / 'build'          # rendered PNGs + PDF (git-ignored)
OUT = ROOT / 'docs' / 'DESIGN.docx'
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
DATE = '2026-12-11'


def render_svg(name):
    """Render docs/diagrams/<name>.svg to tools/docs/build/<name>.png at 2x.

    The browser window must have exactly the SVG's size, otherwise the
    screenshot gets white margins or is cut off, so the width/height
    attributes are read from the <svg> tag first. Edge gets its own
    throw-away profile folder so it never touches the user's browser.
    """
    svg = DIAGRAMS / (name + '.svg')
    head = svg.read_text(encoding='utf-8')[:600]           # the <svg ...> tag is at the top
    w = int(float(re.search(r'\bwidth="([\d.]+)', head).group(1)))
    h = int(float(re.search(r'\bheight="([\d.]+)', head).group(1)))
    png = BUILD / (name + '.png')
    subprocess.run([EDGE, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                    '--user-data-dir=' + str(BUILD / 'prof_svg'),
                    '--force-device-scale-factor=2',       # 2x: sharp when printed
                    f'--window-size={w},{h}',
                    '--screenshot=' + str(png), svg.as_uri()],
                   check=True, capture_output=True)
    return png


BUILD.mkdir(exist_ok=True)
PNG = {n: render_svg(n) for n in ('system-overview', 'firmware-loop', 'webapp-dataflow')}
WIRING = SHOTS / 'wiring.png'
if not WIRING.exists():                                    # crop.py has not been run yet
    sys.exit('tools/slides/shots/wiring.png missing - run python tools/slides/crop.py first')

d = new_document()
footer(d, 'Pressure chamber – Design description · v1.1.0')

# ---- Cover page ---------------------------------------------------------------------------------
para(d, '', after=60)
para(d, '**Pressure chamber**', size=30, color=TEAL, after=4)
para(d, 'Vessel pressure recorder with live camera overlay', size=14, color=MUTED, after=24)
para(d, '**Design description**', size=18, after=4)
para(d, 'Firmware presschamber-1.1.0 · Web app 1.1.0 · Serial protocol 2', size=10, color=MUTED, after=2)
para(d, 'Date: ' + DATE, size=10, color=MUTED, after=2)
para(d, 'Created by **Teknosofen**', size=10, color=MUTED, after=30)
para(d, 'This document explains how the system works and why it is built the way it is. The full '
     'technical reference, with every function name and table, is docs/DESIGN.md in the repository; '
     'operating instructions are in User_Manual.docx.', color=MUTED)
callout(d, 'Note', 'Status on ' + DATE + ': the firmware builds and the web app has been tested end to end '
        'with a fake (scripted) serial port and camera. The sensor has **not yet been tested on real hardware**.')
page_break(d)

toc(d)
page_break(d)

# ---- 1. Purpose -----------------------------------------------------------------------------------
heading(d, '1. What the system is for')
para(d, 'The system records the **pressure in a small pressure vessel** while it is filled, held and '
     'vented, and shows a **live camera image** of the vessel or the test object at the same time. The '
     'pressure, as a number and a scrolling trace, is drawn on top of the camera image. The operator '
     'therefore sees what happens and the pressure that caused it in one picture. The picture can be '
     'recorded as video and the numbers exported as CSV for analysis.')
para(d, 'It is a bench and laboratory tool, **not a safety device**: it neither limits nor relieves '
     'pressure.')
para(d, 'The design is built around these requirements:')
table(d, ['ID', 'Requirement', 'How the design meets it'], [
    ['R1', 'Sample 0–100 psi gauge at 50 Hz with accurate timing', 'Fixed-rate firmware loop with device timestamps'],
    ['R2', 'Reading independent of the loosely regulated USB 5 V', 'Ratiometric reading: ADC reference = the sensor supply'],
    ['R3', 'Pressure overlaid on the live camera image, time-aligned', 'Canvas compositing with an adjustable video delay'],
    ['R4', 'Record the combined picture', 'canvas.captureStream + MediaRecorder (MP4/WebM)'],
    ['R5', 'Export raw numbers', 'CSV with a metadata header'],
    ['R6', 'Mark events in the data', 'Numbered event markers (button or M key)'],
    ['R7', 'Detect corrupted or lost data', 'Protocol 2: checksum + sequence number on every line'],
    ['R8', 'Only real measurements', 'No simulator in the firmware or the page (removed in version 1.1.0)'],
    ['R9', 'Nothing to install; data stays on the PC', 'One HTML file in Chrome/Edge; nothing is uploaded'],
], [1.2, 7.4, 8.4])

# ---- 2. Big picture ---------------------------------------------------------------------------------
heading(d, '2. The big picture')
figure(d, PNG['system-overview'], 17, 'Figure 1 – System overview: vessel, sensor, Nano, camera and the '
       'web page on the PC.')
para(d, 'There are three physical parts:')
bullets(d, [
    '**Vessel and sensor.** The Honeywell 40PC100G is connected to the vessel by a tube only '
    '(pneumatically). It is a gauge sensor: it measures pressure relative to the surrounding air and cannot '
    'measure vacuum.',
    '**Arduino Nano.** Supplies the sensor from its 5 V pin, reads its output voltage 50 times per second '
    'and sends the pressure in kPa to the PC over USB (a CH340 USB-to-serial chip).',
    '**USB camera.** Films the vessel or the test object.',
])
para(d, 'The Nano and the camera are two **independent** USB devices. The web page joins them: it receives '
     'the pressure through Web Serial and the picture through getUserMedia, and puts both on the PC\'s '
     'clock so they line up in time.')

# ---- 3. Hardware ------------------------------------------------------------------------------------
heading(d, '3. Hardware')
figure(d, WIRING, 16, 'Figure 2 – Wiring of the Nano and the 40PC100G (sensor pins labelled by function only).')
callout(d, 'Warning', 'The sensor pins in the wiring diagram are labelled **by function only** (supply, '
        'output, ground). The 40PC pin numbering has not been verified: take the pin numbers from the '
        'Honeywell datasheet before wiring.')
heading(d, '3.1 Why the reading does not depend on the USB voltage', 2)
para(d, 'The 40PC100G is **ratiometric**: its output is a fixed fraction of its supply voltage, '
     '`Vout = Vs × (0.1 + 0.8 × P / 100 psi)`, so 0.5 V at 0 psi and 4.5 V at 100 psi with a 5.0 V supply. '
     'The Nano\'s ADC uses the same 5 V (AVCC) as its reference. The supply voltage therefore cancels out '
     'of the ADC result: `ADC code / 1024 = 0.1 + 0.8 × P / 100 psi`. USB 5 V often varies between 4.6 and '
     '5.2 V, and this choice makes the pressure reading immune to that.')
callout(d, 'Important', 'Do not switch the ADC to the internal 1.1 V reference and do not connect AREF: '
        'either would break the ratiometric reading.')
heading(d, '3.2 Resolution and filtering', 2)
para(d, 'The 0–100 psi range uses about 819 of the 1024 ADC codes, so one ADC step is about **0.84 kPa**. '
     'Each sample is the mean of **64** conversions; with the natural noise acting as dither this gives '
     'roughly **0.1–0.2 kPa** effective resolution and a gentle low-pass filter. A 1 kΩ resistor and 1 µF '
     'capacitor at A0 (RC ≈ 1 ms) remove high-frequency noise before the ADC. The absolute accuracy is set '
     'by the sensor\'s offset and span tolerances (a few kPa); zeroing on the page removes the offset.')

# ---- 4. Firmware ------------------------------------------------------------------------------------
heading(d, '4. Firmware (Arduino Nano)')
para(d, 'The firmware (`src/main.cpp`) is built with PlatformIO. There is one build, `nano_sensor`, which '
     'reads the 40PC100G on A0. There is no simulator: every number the Nano sends is a real reading. The '
     'status line always reports `mode=sensor`; the field is kept only so the line matches the sister '
     'project\'s protocol.')
heading(d, '4.1 The sampling loop', 2)
figure(d, PNG['firmware-loop'], 11, 'Figure 3 – Firmware sampling loop (one pass every 20 ms).')
para(d, 'The loop never waits with `delay()`. It checks whether the next 20 ms deadline has passed and, '
     'if so, takes one sample:')
numbered(d, [
    'Advance the deadline by exactly 20 ms. Using deadlines rather than "20 ms since the last sample" keeps '
    'the average rate at exactly 50 Hz.',
    'If two or more slots were missed, skip them but still count them in the sequence number, so the PC '
    'sees a gap instead of a burst of samples taken microseconds apart.',
    'Note the time (`millis()`) and read the sensor (64 conversions, about 7 ms).',
    'Once per second, send a status line and toggle the LED.',
    'If the reading is implausible, send nothing for this slot. Otherwise send the data line.',
])
heading(d, '4.2 Plausibility check', 2)
para(d, 'A reading close to 0 V or 5 V means an open or shorted wire, not a pressure. Readings outside '
     '2.5–97.5 % of the supply (about −65 to +754 kPa) are therefore **not sent**. They show up on the PC as '
     'missing samples. They are deliberately not sent as zero, because zero would look like a vented vessel.')
heading(d, '4.3 What the Nano sends', 2)
para(d, 'Every line carries a checksum, and every data line carries a sequence number (serial protocol 2, '
     'the same as the sister project SandelinsEarPressure):')
table(d, ['Line', 'Format and example'], [
    ['Data, 50 per second', '`$<seq>,<ms>,<kPa>*<CS>`, e.g. `$3901,39026,19.00*13`'],
    ['Status, once per second', '`# fw=presschamber-1.1.0 proto=2 mode=sensor unit=kPa rate=50 sensor=40PC100G*<CS>`'],
    ['Comment', '`# PressChamber (Nano) ready`'],
], [4.0, 13.0])
bullets(d, [
    '**seq** counts sample slots (sent or not), so a gap means lost or skipped samples.',
    '**ms** is the Nano\'s clock at the moment of the reading.',
    '**kPa** has 2 decimals. The AVR C library cannot print floats with `%f`, so the number is formatted '
    'with `dtostrf`.',
    '**CS** is the XOR of the characters between the first character and `*`, as two hex digits.',
    'The line format is 115200 baud, 8N1, ending in CR LF.',
])
heading(d, '4.4 Uploading and the bootloader', 2)
para(d, 'The Nano is programmed over the same USB cable. When PlatformIO opens the port, the DTR line '
     'resets the Nano and its **bootloader** runs for 1–2 seconds, waiting for new firmware. Two '
     'bootloaders exist, and they listen at different speeds:')
table(d, ['Bootloader', 'Upload speed', 'PlatformIO board'], [
    ['Old (ATmegaBOOT) – most clones, **including ours**', '57600 baud', '`nanoatmega328` (used)'],
    ['New (Optiboot) – genuine Nanos since 2018', '115200 baud', '`nanoatmega328new`'],
], [8.0, 3.5, 5.5])
para(d, 'If the board setting does not match the bootloader, avrdude fails with "not in sync: resp=0x00" or '
     '"programmer is not responding". The bootloader speed has nothing to do with the 115200 baud the '
     'firmware uses afterwards. The same reset also happens when the web page opens the port; the page '
     'waits for the first status line, so the bootloader time does no harm.')

# ---- 5. Web app -----------------------------------------------------------------------------------
heading(d, '5. Web application')
para(d, 'The control panel is **one self-contained HTML file** (`web/press_chamber_recorder.html`) with no '
     'external libraries. It runs in Chrome or Edge, from a local file or any web server, and nothing is '
     'uploaded anywhere.')
figure(d, PNG['webapp-dataflow'], 17, 'Figure 4 – Data flow in the web app: from serial bytes and camera '
       'frames to the screen, the video file and the CSV.')
heading(d, '5.1 From bytes to samples', 2)
numbered(d, [
    'The serial bytes are decoded and split into lines.',
    'Lines in the first 0.5 s after connecting are ignored, because they can be partial.',
    'Each line is checked (format and checksum) and sorted into data, status, comment or bad.',
    'Data is accepted only after the first status line, which tells the page the unit (kPa).',
    'Gaps in the sequence number are counted as missing samples; bad lines are counted as rejected.',
    'Each sample is time-stamped on the PC clock, converted to Pa, zeroed and scaled, and stored.',
])
heading(d, '5.2 Time alignment', 2)
para(d, 'The page has one time base, the PC\'s monotonic clock. The Nano\'s own timestamps are mapped onto '
     'it using the line that arrived with the **smallest delay**, which is the best estimate of the true '
     'offset; the estimate is allowed to drift slowly to follow the crystal. This keeps the real 50 Hz '
     'timing even when USB delivers lines in bursts. The camera image is usually a little late, so the '
     'overlay shows the pressure from **"Video delay"** ago (default 150 ms), which makes the pressure and '
     'the picture line up in the recording.')
heading(d, '5.3 Zero, markers and units', 2)
bullets(d, [
    '**Auto-zero is off by default**, because the vessel may already be pressurised when the Nano is '
    'connected. **Zero now** (button or Z) uses the mean of the last 0.5 s; use it only with the vessel '
    'vented.',
    '**Mark event** (button or M) adds numbered markers Event 1, 2, 3…, shown as dashed lines and written '
    'into the CSV.',
    'The **display unit** (kPa, bar, mbar, psi, Pa, hPa, mmHg, cmH2O) is chosen on the page. The Nano '
    'always sends kPa, so changing the unit never needs new firmware.',
])
heading(d, '5.4 Overlay, recording and export', 2)
bullets(d, [
    'Each screen frame, the camera image is drawn onto a canvas, and the reading, peak, session time and '
    'scrolling trace are drawn on top. The trace keeps short spikes visible by drawing the minimum and '
    'maximum of each pixel column.',
    'The canvas itself is recorded (MP4 if the browser supports it, otherwise WebM), so the video shows '
    'exactly what the screen shows. PNG snapshots use the same canvas.',
    'The CSV holds every sample with PC time, device time, raw and corrected pressure, recording time and '
    'markers, after a header with the settings, firmware, link statistics and data source.',
    'Settings are kept in the browser (localStorage). Samples and video live only in memory until saved; '
    'the browser asks before leaving with unsaved data.',
])

# ---- 6. Design decisions -------------------------------------------------------------------------------
heading(d, '6. Design decisions')
table(d, ['Decision', 'Reason'], [
    ['Ratiometric reading with AVCC as reference', 'Pressure independent of the USB supply voltage'],
    ['64× oversampling per sample', 'About 5× finer resolution than one ADC step, plus low-pass filtering'],
    ['Deadline scheduler that skips late slots', 'Exact 50 Hz on average; no bursts of mistimed samples'],
    ['Implausible readings skipped, not sent as 0', 'A broken wire must not look like a vented vessel'],
    ['Firmware always sends kPa; unit chosen on the page', 'One firmware for all users; no reflashing to change unit'],
    ['Checksum + sequence number on every line', 'Corrupted and lost data are detected and counted'],
    ['Status line once per second', 'The page always knows the firmware version and the unit'],
    ['No simulator (removed in 1.1.0)', 'Test data can never be mistaken for a real measurement'],
    ['Auto-zero off by default', 'The vessel may be pressurised when connecting'],
    ['Single HTML file, no libraries', 'No installation, works offline, nothing leaves the PC'],
    ['Record the composite canvas', 'The video contains the overlay exactly as seen on screen'],
    ['Same protocol and page structure as SandelinsEarPressure', 'Fixes and features can be shared between the projects'],
], [7.5, 9.5])

# ---- 7. Limitations ---------------------------------------------------------------------------------------
heading(d, '7. Known limitations')
bullets(d, [
    '**Not tested on real hardware yet**: the sensor is not wired, and the real port, rate and zero offset '
    'are still to be checked.',
    '**Sensor pin numbers are unverified**: use the Honeywell datasheet.',
    'The plausibility window lets readings up to about 754 kPa (≈ 109 psi) through, i.e. a little above the '
    'sensor\'s 100 psi range, where the reading is no longer specified.',
    'Gauge sensor: it cannot show vacuum, and it is referenced to the room air pressure.',
    '**Zero now** and the scale factor apply to samples stored after the change, not to earlier data.',
    'The video freezes while the browser tab is hidden (the browser pauses drawing); data reception '
    'continues.',
])

# ---- 8. Verification ----------------------------------------------------------------------------------------
heading(d, '8. Verification (' + DATE + ')')
table(d, ['Test', 'Result'], [
    ['Build the firmware (nano_sensor, 1.1.0)', 'Pass; RAM ≈ 17 %, flash ≈ 23 %'],
    ['Web app in headless Edge with a fake serial port and fake camera', '50 Hz, 0 rejected lines, 0 missing samples'],
    ['Same set-up: Mark event and recording', 'All work as designed'],
    ['Real Nano with the 40PC100G', '**Not yet done**'],
], [9.5, 7.5])

d.save(OUT)
pages = update_fields_with_word(OUT, BUILD / 'DESIGN.pdf')
print('wrote', OUT, '-', pages, 'pages' if pages else '(open in Word and update fields)')
