# =============================================================================
# build_manual.py - builds docs/User_Manual.docx (operator manual)
# =============================================================================
#
# usage (from the repository root):
#     node tools/slides/capture.js sensor        # screenshots used as figures
#     python tools/slides/crop.py
#     python tools/slides/build_deck.py          # also makes the *_overview.png crops
#     python tools/docs/build_manual.py
#
# Structure (written for the "just get it started" user): how to use it
# first (sections 1-8), then troubleshooting with the USB driver (9),
# safety (10), and last the technical/maintenance part (11: firmware
# upload). Cross-references to section numbers are typed in the text:
# update them if the order changes.
#
# All manual text lives in this file: edit it here and re-run, rather than
# editing the .docx by hand (hand edits are lost on the next build).
# The table of contents and page numbers are filled in by Word at the end
# (docxkit.update_fields_with_word), which also writes a PDF to
# tools/docs/build/ for checking the layout.
#
# Needs python-docx (pip install python-docx); Word for the field update.
# =============================================================================

import sys
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH

sys.path.insert(0, str(Path(__file__).resolve().parent))   # find docxkit next to this script
from docxkit import (TEAL, MUTED, new_document, para, heading, page_break, numbered, bullets,
                     callout, table, figure, toc, footer, update_fields_with_word)

ROOT = Path(__file__).resolve().parents[2]                 # repository root
SHOTS = ROOT / 'tools' / 'slides' / 'shots'                # screenshots from the slide tools
BUILD = Path(__file__).resolve().parent / 'build'          # PDF for checking (git-ignored)
OUT = ROOT / 'docs' / 'User_Manual.docx'
VERSION_LINE = 'Web app version 1.1.0 · Firmware presschamber-1.1.0'
DATE = '2026-12-11'

d = new_document()
footer(d, 'Pressure chamber – User manual · v1.1.0')

# ---- Cover page ---------------------------------------------------------------------------------
para(d, '', after=60)
para(d, '**Pressure chamber**', size=30, color=TEAL, after=4)
para(d, 'Vessel pressure recorder with live camera overlay', size=14, color=MUTED, after=24)
para(d, '**User manual**', size=18, after=4)
para(d, VERSION_LINE, size=10, color=MUTED, after=2)
para(d, 'Date: ' + DATE, size=10, color=MUTED, after=2)
para(d, 'Created by **Teknosofen**', size=10, color=MUTED, after=40)
callout(d, 'Important', 'This is a laboratory and bench tool, not a safety device. It does not limit or '
        'control the pressure in the vessel. Never pressurise the vessel or the sensor beyond the limits in '
        'their datasheets, and use the vessel\'s own safety valve and pressure gauge as usual.')
page_break(d)

toc(d)
page_break(d)

# ---- 1. What the system does --------------------------------------------------------------------
heading(d, '1. What the system does')
para(d, 'The system measures the air pressure in a small pressure vessel and shows it on top of a live '
     'camera image of the vessel or the sample inside it. You therefore see the pressure and what happens '
     'in the vessel in one picture, for example while filling, holding and venting.')
para(d, 'The pressure is drawn **on top of the camera image** as a large number and a scrolling curve. The '
     'combined picture can be recorded as a video file, and all pressure values can be saved as a CSV file '
     'for analysis.')
para(d, 'Everything runs in the web browser on your PC. No software is installed, and no data leave the computer.')

# ---- 2. What you need ---------------------------------------------------------------------------
heading(d, '2. What you need')
table(d, ['Item', 'Notes'], [
    ['PC', 'Windows or macOS with **Google Chrome or Microsoft Edge** (desktop). Other browsers cannot talk to the sensor.'],
    ['Pressure sensor unit', 'Arduino Nano with a Honeywell 40PC100G pressure sensor (0–100 psi, about 0–690 kPa, '
     'relative to the room air), with its USB cable. It measures 50 times per second. It may need the CH340 USB driver, see 9.1.'],
    ['Pressure tube', 'Connects the sensor\'s pressure port to the vessel. Rated for the pressures you use.'],
    ['Camera', 'Any USB camera or webcam that shows the vessel or the sample.'],
    ['The program file', '**press_chamber_recorder.html** (in the web folder of the project).'],
], [4.0, 13.0])

# ---- 3. Setting up ------------------------------------------------------------------------------
heading(d, '3. Setting up')
numbered(d, [
    'Connect the pressure tube between the sensor and the vessel. The vessel should be **vented** (open to the room air) for now.',
    'Plug the **pressure sensor unit** into a USB port.',
    'Plug the **camera** into another USB port.',
    'Close any other program that uses the camera or the sensor (for example a camera app, PlatformIO\'s Serial Monitor or the Arduino IDE). Only one program at a time can use each of them.',
    'Open **press_chamber_recorder.html** in Chrome or Edge (double-click it, or drag it into a browser window).',
    'The first time, the browser asks for permission to use the camera. Click **Allow**.',
])
callout(d, 'Tip', 'The page remembers all settings in the side panel until next time. If the sensor does not '
        'show up in the browser\'s list when you connect it (section 5.1), see the USB driver in section 9.1.')

# ---- 4. The screen ------------------------------------------------------------------------------
page_break(d)
heading(d, '4. The screen')
figure(d, SHOTS / 'sensor_overview.png', 17.0, 'Figure 1. Main screen with the sensor and the camera connected, '
       'during a recording. (The camera image is an example picture.)')
table(d, ['Area', 'What it shows'], [
    ['Status pills (top right)', 'Sensor: not connected / connected with samples per second (green) / waiting or no data '
     '(yellow). Camera: off, or the camera name and picture size.'],
    ['Video area', 'The camera image with the overlay: current pressure and peak (top left), time and label (top '
     'right), and the pressure curve of the last seconds (bottom).'],
    ['Readout strip', 'Pressure now, highest (Peak) and lowest value since the last zero or Reset.'],
    ['Action buttons', 'Start/stop recording, Mark event, Snapshot (PNG), Save CSV, Clear data.'],
    ['Whole session', 'The complete pressure curve since the start, with markers and recordings (red shading).'],
    ['Side panel', 'Settings: Sensor, Camera, Calibration, Overlay on video, Export.'],
], [4.0, 13.0])

# ---- 5. Recording a session ---------------------------------------------------------------------
heading(d, '5. Recording a session')
heading(d, '5.1 Start the camera and the sensor', 2)
numbered(d, [
    'Under **Camera**, click **Start camera**. If the wrong camera starts (for example a laptop\'s built-in '
    'webcam), choose the right one in the **Camera** list; the picture switches at once.',
    'If the image is mirrored or upside down, tick **Mirror image** or **Flip upside down**.',
    'Under **Sensor**, click **Connect sensor**, choose **USB-SERIAL CH340 (COM…)** in the browser\'s list and click **Connect**.',
    'Wait about 2 seconds (the sensor unit restarts when it is connected). The Sensor pill turns green: "connected · 50 Hz".',
    'With the vessel **vented**, click **Zero now** (or press **Z**). The pressure should now read about 0.',
])
callout(d, 'Note', 'Automatic zeroing when the sensor connects is **off** on purpose: if the vessel were already '
        'under pressure, that pressure would be taken as zero and every reading would be wrong. Only zero while '
        'the vessel is open to the room air.')
heading(d, '5.2 Perform the measurement', 2)
numbered(d, [
    'Click **Start recording** (red button). A blinking red dot and the recording time appear.',
    'Fill, hold and vent the vessel as your procedure says. Click **Mark event** (or press **M**) at each '
    'important moment, for example start of filling, valve closed, start of venting. The markers are numbered '
    'Event 1, Event 2, … in order; note down what each number means.',
    'Click **Reset** in the readout strip to restart Peak and Lowest for the next cycle.',
    'Click **Stop recording**. The video file is saved to your Downloads folder.',
    'Click **Save CSV** to save the pressure data, also to Downloads.',
])
heading(d, '5.3 Finish', 2)
numbered(d, [
    'Vent the vessel.',
    'Check that the video and CSV files are in Downloads.',
    'Click **Clear data** before the next test, so that the sessions are not mixed.',
    'Click **Disconnect sensor** and **Stop camera**, or simply close the page.',
])
callout(d, 'Warning', 'Closing or reloading the page deletes all data that have not been saved. The browser asks '
        'for confirmation if there are unsaved data.')

# ---- 6. Keyboard shortcuts and markers ----------------------------------------------------------
heading(d, '6. Keyboard shortcuts and markers')
table(d, ['Key', 'Action'], [
    ['M', 'Add a numbered event marker (Event 1, Event 2, …) at this moment.'],
    ['Z', 'Zero now: the mean pressure of the last 0.5 s becomes the new zero. Only with the vessel vented.'],
], [3.0, 14.0])
para(d, 'Shortcuts do not work while you are typing in a text field. Markers appear as dashed lines in the video '
     'curve and in the Whole session chart, and in the **marker** column of the CSV file.')

# ---- 7. Settings --------------------------------------------------------------------------------
heading(d, '7. Settings')
table(d, ['Setting', 'Meaning'], [
    ['Baud rate', 'Must be 115200 (the sensor unit\'s speed). Can only be changed while disconnected.'],
    ['Camera / Resolution', 'Which camera and which picture size. "Auto" lets the camera choose.'],
    ['Mirror image / Flip upside down', 'Turn the image the right way round. Also applies to recordings and snapshots.'],
    ['Sensor sends', 'Unit of the numbers from the sensor. Set automatically from the sensor unit (kPa).'],
    ['Show as', 'Unit on the screen and in the last CSV column: kPa, bar, mbar, psi, Pa, hPa, mmHg or cmH2O.'],
    ['Scale factor', 'Calibration gain. Leave at 1 unless the sensor has been checked against a reference gauge.'],
    ['Readout averaging', 'Smooths the numbers (not the curve). 100 ms is a good default.'],
    ['Zero automatically', 'Sets the zero from the first second after connecting. Off by default (see 5.1).'],
    ['Show reading / Show pressure trace', 'Turn the number and the curve in the video on or off.'],
    ['Trace window', 'How many seconds the curve in the video shows.'],
    ['Vertical range', 'Automatic (at least 10 kPa high), or Fixed with your own minimum and maximum.'],
    ['Size / Background opacity', 'Size of the overlay and darkness of the boxes behind it.'],
    ['Video delay', 'The camera image lags reality. Increase the delay until a pressure change lines up with what you see.'],
    ['Label shown in video', 'Free text shown in the video, e.g. "Test 3, vessel A".'],
    ['CSV format', 'Comma/decimal point, or semicolon/decimal comma for Swedish Excel.'],
], [5.0, 12.0])

# ---- 8. Output files ----------------------------------------------------------------------------
heading(d, '8. Output files')
table(d, ['File', 'Content'], [
    ['press_chamber_<date>_<time>.mp4 (or .webm)', 'The video exactly as shown on screen, with the overlay.'],
    ['press_chamber_<date>_<time>.csv', 'All pressure samples of the session (see below).'],
    ['press_chamber_<date>_<time>.png', 'Snapshot of the video area.'],
], [7.0, 10.0])
para(d, 'The CSV file starts with lines beginning with **#** that describe the session: program version, session '
     'start time, units, scale factor, zero offset, video delay, label, number of markers, firmware and sensor, and '
     'data quality (**rejected_lines**, **missing_samples**). Then follow the columns:')
table(d, ['Column', 'Meaning'], [
    ['time_s', 'Seconds since the first sample.'],
    ['device_ms', 'Time stamp from the sensor unit (ms).'],
    ['raw_Pa', 'Pressure in Pa before zero and scale factor.'],
    ['pressure_Pa', 'Corrected pressure in Pa.'],
    ['pressure_<unit>', 'Corrected pressure in the "Show as" unit.'],
    ['recording_time_s', 'Seconds since the start of the video recording (empty outside recordings). Use it to find the matching moment in the video.'],
    ['marker', 'Marker text (Event 1, …), if a marker was placed at that moment.'],
], [4.0, 13.0])
callout(d, 'Tip', 'Excel shows the # lines as ordinary rows. In analysis tools, skip them as comments, e.g. Python '
        'pandas: read_csv(file, comment="#").')

# ---- 9. Troubleshooting ------------------------------------------------------------------------
heading(d, '9. Troubleshooting')
table(d, ['Problem', 'What to do'], [
    ['"Web Serial is not available"', 'Use Chrome or Edge on a desktop computer.'],
    ['"USB2.0-Serial" with a yellow triangle in Device Manager', 'The CH340 driver is missing. Install it as described in section 9.1.'],
    ['The sensor is not in the browser\'s list', 'Check the USB cable. Close any other program that uses the sensor (Serial Monitor, Arduino IDE). Install the CH340 driver (9.1).'],
    ['"Could not open the serial port"', 'Another program has the port open. Close it and try again.'],
    ['Upload: "not in sync" / "programmer is not responding"', 'The bootloader setting does not match the board (section 11.1).'],
    ['Upload: "Access denied"', 'Close the measurement page and the Serial Monitor, then upload again.'],
    ['Sensor pill: "waiting for status"', 'Normal for about 2 seconds after connecting. If it stays, ask the person who maintains the unit to upload the firmware again (section 11.1).'],
    ['Sensor pill: "no data"', 'Check that the baud rate is 115200. Unplug and re-plug the sensor unit, then connect again.'],
    ['Sensor pill shows "% lost"', 'Some samples were lost. Small values (< 1 %) are harmless. Large values: try another USB port or cable; avoid USB hubs.'],
    ['Pressure is not 0 with the vessel vented', 'Press Z with the vessel open to the room air.'],
    ['"Camera is in use by another program"', 'Close any other program that uses the camera.'],
    ['Wrong camera shown', 'Choose the right camera in the Camera list.'],
    ['Pressure curve lags or leads the video', 'Adjust Video delay.'],
    ['Video freezes in the recording', 'Keep the browser window visible during recording. A hidden or minimised window pauses the picture.'],
], [6.0, 11.0])

heading(d, '9.1 USB driver for the sensor unit (CH340)', 2)
para(d, 'The sensor unit talks to the PC through a small USB-to-serial chip called **CH340**. Windows 10 and 11 '
     'usually install the driver by themselves the first time the unit is plugged in. Check it once on every new PC:')
numbered(d, [
    'Plug in the sensor unit. Right-click the **Start** button and choose **Device Manager**.',
    'Open **Ports (COM & LPT)**. If you see **USB-SERIAL CH340 (COM…)**, the driver is installed and you can skip the rest of this section.',
    'If the unit instead appears under **Other devices** as **USB2.0-Serial** with a yellow warning triangle, download '
    '**CH341SER.EXE** from the chip maker WCH: www.wch-ic.com/downloads/CH341SER_EXE.html',
    'Run CH341SER.EXE and click **INSTALL**. Administrator rights are needed; ask your IT department if Windows refuses.',
    'Unplug and re-plug the sensor unit. Device Manager should now show **USB-SERIAL CH340 (COM…)**.',
])
callout(d, 'Tip', 'No new device appears at all? Try another USB cable: many cables only carry power. The COM '
        'number can change when you use another USB socket; that is normal. On macOS install WCH\'s CH34x driver '
        'if the unit is not found; Linux has the driver built in.')

# ---- 10. Safety and good practice ---------------------------------------------------------------
heading(d, '10. Safety and good practice')
bullets(d, [
    'The sensor measures up to 100 psi (about 690 kPa). Check the sensor\'s proof and burst pressure, and the '
    'vessel\'s and tube\'s ratings, in their datasheets before testing. Never exceed the lowest of them.',
    'The system only measures. It does not control or limit the pressure: use the vessel\'s own safety valve and gauge.',
    'Check that the sensor is suitable for what is in the vessel (see the Honeywell datasheet). Dry, clean air is safe.',
    'Vent the vessel before connecting or disconnecting the tube.',
    'Recordings and CSV files are stored in the Downloads folder. Move them to your project storage.',
])

# ---- 11. Technical information and maintenance -------------------------------------------------
# Placed last on purpose: everyday users never need it.
heading(d, '11. Technical information and maintenance')
para(d, 'This section is for the person who maintains the sensor unit. You do not need it to make measurements.')
heading(d, '11.1 Uploading the firmware (only when it changes)', 2)
para(d, 'The sensor unit is delivered with its program (firmware) installed. You only need this section if the '
     'firmware has to be installed again or updated. It is done from VS Code with the PlatformIO extension:')
numbered(d, [
    'Close the measurement page and any Serial Monitor: the upload needs the COM port.',
    'Open the project folder in VS Code. There is one build environment, **nano_sensor**, which PlatformIO '
    'selects by default.',
    'Click **Upload** (the → arrow in the status bar) and wait for **SUCCESS**.',
])
para(d, 'The Nano has a small **bootloader** program that receives new firmware for a second or two after each '
     'restart. There are two kinds, and they listen at different speeds. The project setting must match the board:')
table(d, ['', 'Old bootloader', 'New bootloader'], [
    ['Upload speed', '57600 baud', '115200 baud'],
    ['Found on', 'most clone Nanos, and Arduino Nanos made before 2018', 'Arduino Nanos made since 2018'],
    ['Setting in platformio.ini', '`board = nanoatmega328`', '`board = nanoatmega328new`'],
    ['Our sensor unit', '**✔ this one (project default)**', ''],
], [4.0, 6.5, 6.5])
callout(d, 'Note', 'If the upload stops with **"not in sync"** or **"programmer is not responding"**, the setting '
        'does not match the bootloader: change `board` and upload again. If it stops with **"Access denied"**, '
        'another program (usually the measurement page) is still using the port.')

d.save(OUT)
BUILD.mkdir(exist_ok=True)
pages = update_fields_with_word(OUT, BUILD / 'User_Manual.pdf')
print('saved', OUT, '| pages:', pages)
