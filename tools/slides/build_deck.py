# =============================================================================
# build_deck.py - builds docs/User_Guide_Slides.pptx from the screenshots
# =============================================================================
#
# usage:  python tools/slides/build_deck.py [shotsDir]
#           shotsDir = folder with the output of capture.js and crop.py
#                      (default: tools/slides/shots)
#
# Produces a 12-slide, 16:9 deck in the project's teal style (#0A6C74).
# Written for end users: everyday use comes first, the technical slides
# (hardware/wiring and firmware upload) come last.
#    1 title                       7 recording and event markers
#    2 page overview + callouts    8 whole-session chart and CSV export
#    3 connecting the sensor       9 troubleshooting table
#    4 camera                     10 CH340 USB driver (goes with troubleshooting)
#    5 units and zero             11 hardware + wiring diagram (technician)
#    6 what is drawn on the video 12 uploading + bootloader (technician)
# The troubleshooting table refers to slides 10 and 12 by number: update it
# if the order changes.
#
# Slide text lives in this file: edit it here and re-run, rather than editing
# the .pptx by hand (hand edits are lost on the next build).
# The helper functions (text, frame, picture, badge, steps) are the same as in
# SandelinsEarPressure/tools/slides/build_deck.py.
#
# Needs python-pptx and Pillow (pip install python-pptx pillow).
# =============================================================================

import json
import os
import sys

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---- Paths ------------------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))                       # tools/slides
SHOTS = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, 'shots')
OUT = os.path.join(HERE, '..', '..', 'docs', 'User_Guide_Slides.pptx')  # docs/ in the repo
P = lambda n: os.path.join(SHOTS, n)                                     # path of a screenshot file

# ---- Style ------------------------------------------------------------------------------------
# Same colours as the web page and the Word documents.
TEAL = RGBColor(0x0A, 0x6C, 0x74)     # title bars, headings
DARK = RGBColor(0x1F, 0x29, 0x33)     # body text
GREY = RGBColor(0x55, 0x60, 0x6B)     # secondary text
RED = RGBColor(0xC6, 0x28, 0x28)      # callout badges, warnings
LIGHT = RGBColor(0xEE, 0xF4, 0xF5)    # info box / alternate table rows
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = 'Segoe UI'                     # Windows UI font; PowerPoint substitutes it elsewhere

# ---- Presentation -----------------------------------------------------------------------------
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)   # 16:9
SW, SH = prs.slide_width, prs.slide_height
BLANK = prs.slide_layouts[6]          # layout 6 of the default template = blank (no placeholders)

S = 1.5                               # PNG px per CSS px (capture.js deviceScaleFactor)
L = Inches(0.5)                       # left margin of slide content
TOP = Inches(1.35)                    # top of content area, below the title bar


def text(slide, x, y, w, h, paras, size=18, color=DARK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """Add a word-wrapped text box.

    paras: list of paragraphs, each either a plain string or a tuple
    (string, options) where options may contain size, color, bold,
    bullet (True = prefix a bullet) and after (space after, pt).
    The keyword arguments are the defaults for paragraphs without options.
    """
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, p in enumerate(paras):
        s, o = (p, {}) if isinstance(p, str) else p
        # A new text frame already has one empty paragraph: use it for the first.
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        r = para.add_run()
        r.text = ('•  ' if o.get('bullet', False) else '') + s     # simple typed bullet
        f = r.font
        f.name = FONT
        f.size = Pt(o.get('size', size))
        f.bold = o.get('bold', bold)
        f.color.rgb = o.get('color', color)
        para.space_after = Pt(o.get('after', 8))
    return tb


def frame(title, subtitle=None):
    """New content slide: teal title bar, optional grey subtitle, slide number bottom right."""
    s = prs.slides.add_slide(BLANK)
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, SW, Inches(1.0))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()        # no outline
    text(s, Inches(0.5), Inches(0.12), Inches(12.3), Inches(0.8), [title], size=30, color=WHITE, bold=True,
         anchor=MSO_ANCHOR.MIDDLE)
    if subtitle:
        text(s, Inches(0.5), Inches(1.1), Inches(12.3), Inches(0.5), [subtitle], size=16, color=GREY)
    # Slide number (the slide was just added, so the count is its number).
    text(s, SW - Inches(1.2), SH - Inches(0.45), Inches(0.9), Inches(0.35), [str(len(prs.slides))],
         size=11, color=GREY, align=PP_ALIGN.RIGHT)
    return s


def picture(slide, name, x, y, maxw, maxh, border=True):
    """Insert screenshot `name`, scaled to fit inside maxw x maxh and centred in that box.

    Returns (left, top, width, height, scale) where scale = slide EMU per
    image pixel; the overview slide uses it to place callouts on the image.
    """
    iw, ih = Image.open(P(name)).size
    k = min(maxw / iw, maxh / ih)                 # keep the aspect ratio
    w, h = int(iw * k), int(ih * k)
    l, t = x + (maxw - w) // 2, y + (maxh - h) // 2
    pic = slide.shapes.add_picture(P(name), l, t, w, h)
    if border:                                    # thin grey frame separates light screenshots from the slide
        pic.line.color.rgb = RGBColor(0xC8, 0xD0, 0xD6)
        pic.line.width = Pt(0.75)
    return l, t, w, h, k


def badge(slide, n, cx, cy, d=Inches(0.42), fill=RED):
    """Round numbered callout (white number on a red disc) centred on (cx, cy)."""
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, int(cx - d / 2), int(cy - d / 2), d, d)
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.color.rgb = WHITE                      # white ring keeps it readable on dark video
    c.line.width = Pt(1.5)
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    r = tf.paragraphs[0].add_run()
    r.text = str(n)
    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    r.font.size = Pt(14)
    r.font.bold = True
    r.font.color.rgb = WHITE
    r.font.name = FONT


def steps(slide, x, y, w, h, items, size=17):
    """Numbered step list. Each item is a plain string, or (bold heading, grey detail line)."""
    paras = []
    for i, it in enumerate(items, 1):
        if isinstance(it, tuple):
            paras.append((f'{i}.  {it[0]}', {'bold': True, 'size': size, 'after': 2}))
            paras.append((it[1], {'size': size - 3, 'color': GREY, 'after': 10}))
        else:
            paras.append((f'{i}.  {it}', {'size': size, 'after': 10}))
    return text(slide, x, y, w, h, paras)



# ---- Extra crops made from the full screenshots ----------------------------------------------
# r = region boxes (CSS px) from capture.js. The overview images run from the
# top of the page down to just below the action row (10 CSS px margin);
# this page has no separate marker row.
r = json.load(open(P('sensor_rects.json')))
bottom_css = r['actions'][1] + r['actions'][3] + 10
full = Image.open(P('sensor_full.png'))
full.crop((0, 0, full.width, int(bottom_css * S))).save(P('sensor_overview.png'))
# Status pills (top right of the page, ending with the credit text): 6 CSS px
# margin left/top/bottom; on the right the crop runs to 8 CSS px from the page
# edge, because the nowrap credit text extends past the measured pills box.
pr = r['pills']
full.crop((int((pr[0] - 6) * S), int((pr[1] - 6) * S),
           full.width - int(8 * S), int((pr[1] + pr[3] + 6) * S))).save(P('sensor_pills.png'))

# ---- 1. Title ---------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, SW, SH)     # full-slide teal background
bg.fill.solid()
bg.fill.fore_color.rgb = TEAL
bg.line.fill.background()
text(s, Inches(0.8), Inches(1.1), Inches(6.6), Inches(1.7), ['Pressure chamber recorder'], size=44, color=WHITE, bold=True)
text(s, Inches(0.8), Inches(3.1), Inches(6.6), Inches(2.4), [
    'Vessel pressure overlaid on a live camera image',
    ('How to set up the device and use the control panel', {'size': 18, 'color': RGBColor(0xCF, 0xE6, 0xE8)})],
    size=22, color=WHITE)
text(s, Inches(0.8), Inches(6.3), Inches(9), Inches(0.5),
     ['Teknosofen  ·  Arduino Nano + Honeywell 40PC100G  ·  web app v1.1'],
     size=14, color=RGBColor(0xCF, 0xE6, 0xE8))
picture(s, 'sensor_stage.png', Inches(7.6), Inches(1.4), Inches(5.3), Inches(4.7), border=False)

# ---- 2. Page overview with callouts ------------------------------------------------------------
s = frame('1  The page at a glance', 'Open web/press_chamber_recorder.html in Chrome or Edge (Web Serial is needed)')
l, t, w, h, k = picture(s, 'sensor_overview.png', L, TOP + Inches(0.35), Inches(8.3), Inches(5.65))


def at(rect, fx=0.0, fy=0.0):
    """Slide position of a point in a region: rect in CSS px, fx/fy = fraction of its width/height.

    CSS px -> PNG px (x S) -> slide EMU (x k, the picture's scale) + picture offset.
    """
    return l + rect[0] * S * k + rect[2] * S * k * fx, t + rect[1] * S * k + rect[3] * S * k * fy


# (region, fx, fy): where each badge sits. Chosen so the badges land on empty
# space or on a region's edge, not on top of the text they point at.
callouts = [('pills', -0.045, 0.5), ('stage', 0.5, 0.3), ('readout', 0.25, 0.5), ('actions', 0.75, 0.5),
            ('sensor', 1.0, 0.08), ('camera', 1.0, 0.08), ('calibration', 1.0, 0.08)]
for i, (key, fx, fy) in enumerate(callouts, 1):
    badge(s, i, *at(r[key], fx, fy))
# Legend on the right: the same numbered badges with a short explanation.
labels = ['Status: sensor and camera', 'Live video with pressure overlay', 'Pressure now / peak / lowest',
          'Record, Mark event (M), snapshot, CSV', 'Sensor connection', 'Camera choice',
          'Units and zero (Z key)']
y0 = TOP + Inches(0.5)
for i, lab in enumerate(labels, 1):
    yy = y0 + Inches(0.62) * (i - 1)
    badge(s, i, Inches(9.25), yy + Inches(0.2))
    text(s, Inches(9.6), yy, Inches(3.5), Inches(0.5), [lab], size=16, anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(9.0), y0 + Inches(0.62) * 7 + Inches(0.1), Inches(4), Inches(0.8),
     ['Below: whole-session chart, overlay settings and CSV export.'], size=13, color=GREY)

# ---- 3. Connect the sensor ---------------------------------------------------------------------
s = frame('2  Connect the sensor')
picture(s, 'sensor_sensor.png', L, TOP + Inches(0.2), Inches(5.2), Inches(3.9))
picture(s, 'sensor_pills.png', L, TOP + Inches(4.4), Inches(5.2), Inches(0.9))
text(s, L, TOP + Inches(5.35), Inches(5.2), Inches(0.4), ['Green = connected and receiving data. Yellow = connected, but no data yet.'],
     size=13, color=GREY)
steps(s, Inches(6.2), TOP + Inches(0.3), Inches(6.7), Inches(5.6), [
    ('Click "Connect sensor"', 'Chrome lists the serial ports: choose "USB-SERIAL CH340 (COMx)" and click Connect.'),
    ('Wait 1–2 seconds', 'The Nano restarts when the port opens (bootloader). Then the pill turns green: "connected · 50 Hz".'),
    ('Check the Device line', 'Shows the firmware version, the sensor type (40PC100G) and the sample rate.'),
    ('Check the Link line', '"0 rejected · 0 missing" means every sample arrived intact (checksums and numbering).'),
    ('Keep the baud rate at 115200', 'Only change it if the firmware was built with a different rate.'),
], size=17)

# ---- 4. Camera ---------------------------------------------------------------------------------
s = frame('3  Start the camera')
picture(s, 'sensor_camera.png', L, TOP + Inches(0.3), Inches(5.2), Inches(4.4))
steps(s, Inches(6.2), TOP + Inches(0.3), Inches(6.7), Inches(5.6), [
    ('Close other camera programs first', 'A camera can only be used by one program at a time.'),
    ('Click "Start camera" and allow access', 'The browser asks once for permission to use the camera.'),
    ('Pick your camera in "Camera"', 'Laptops often start with the built-in webcam: choose the USB camera in the list.'),
    ('Resolution', '"Auto" is fine; choose a fixed size if the image looks soft.'),
    ('Mirror / Flip', 'Turn the image the right way round. These also apply to the recording.'),
], size=17)

# ---- 5. Units and zero -------------------------------------------------------------------------
s = frame('4  Units and zero')
picture(s, 'sensor_calibration.png', L, TOP + Inches(0.2), Inches(5.2), Inches(5.6))
steps(s, Inches(6.2), TOP + Inches(0.3), Inches(6.7), Inches(5.6), [
    ('"Sensor sends" is set automatically', 'The Nano reports kPa and the page picks that up from its status line.'),
    ('"Show as": choose the display unit', 'kPa, bar, mbar, psi, Pa, hPa, mmHg, cmH2O. The CSV file always contains Pa as well.'),
    ('Zero only with the vessel vented', 'Click "Zero now" or press Z while the vessel is open to the room air.'),
    ('Auto-zero is off on purpose', 'If the vessel is already under pressure when you connect, auto-zero would subtract that pressure.'),
    ('Scale factor stays 1', 'Use it only to correct a sensor checked against a reference gauge.'),
], size=17)

# ---- 6. Overlay settings -----------------------------------------------------------------------
s = frame('5  What is drawn on the video')
picture(s, 'sensor_overlay.png', L, TOP + Inches(0.15), Inches(4.2), Inches(5.75))
picture(s, 'sensor_stage.png', Inches(4.95), TOP + Inches(0.15), Inches(4.4), Inches(3.4))
text(s, Inches(9.6), TOP + Inches(0.15), Inches(3.4), Inches(5.8), [
    ('Reading', {'bold': True, 'after': 2}), ('Big number + peak, top left.', {'size': 14, 'color': GREY}),
    ('Pressure trace', {'bold': True, 'after': 2}), ('Window 5–60 s; range automatic or fixed min/max.', {'size': 14, 'color': GREY}),
    ('Size and opacity', {'bold': True, 'after': 2}), ('Scale the overlay; darken its background for contrast.', {'size': 14, 'color': GREY}),
    ('Video delay', {'bold': True, 'after': 2}), ('The camera image lags. Raise the delay until a pressure change lines up with what you see.', {'size': 14, 'color': GREY}),
    ('Label', {'bold': True, 'after': 2}), ('E.g. "Vessel A", shown top right with the time.', {'size': 14, 'color': GREY}),
], size=17)
text(s, Inches(4.95), TOP + Inches(3.75), Inches(4.4), Inches(2), [
    'Everything you see in the video area, overlay included, is exactly what gets recorded and saved in snapshots.'],
    size=15, color=TEAL)

# ---- 7. Recording and markers -----------------------------------------------------------------
s = frame('6  Record and mark events')
picture(s, 'sensor_controls.png', L, TOP + Inches(0.2), Inches(12.3), Inches(0.9))
picture(s, 'sensor_readout.png', L, TOP + Inches(1.4), Inches(6.0), Inches(1.4))
steps(s, L, TOP + Inches(3.1), Inches(6.1), Inches(3.0), [
    ('"Start recording"', 'Records the video area to an MP4 (or WebM) file; stop to save it. The timer shows the length.'),
    ('"Snapshot (PNG)"', 'Saves the current picture with the overlay.'),
], size=16)
steps(s, Inches(6.9), TOP + Inches(1.4), Inches(6.0), Inches(4.6), [
    ('"Mark event" or the M key', 'Adds a numbered marker (Event 1, Event 2, …) at that moment: a dashed line in the trace and in the CSV.'),
    ('Mark as it happens', 'E.g. start of filling, valve closed, start of venting. Note what each number means.'),
    ('Peak and lowest', 'Hold the extremes since the last "Reset": handy for reading off the maximum pressure.'),
], size=16)

# ---- 8. Session chart + export ----------------------------------------------------------------
s = frame('7  Review the session and save the data')
picture(s, 'sensor_session.png', L, TOP + Inches(0.2), Inches(12.3), Inches(3.2))
picture(s, 'sensor_export.png', L, TOP + Inches(3.6), Inches(3.6), Inches(2.4))
steps(s, Inches(4.5), TOP + Inches(3.6), Inches(8.3), Inches(2.6), [
    ('Whole-session chart', 'Every sample since connecting; recordings are shaded red, markers dashed.'),
    ('"Save CSV"', 'Header lines (start time, units, zero offset, firmware), then time, raw and zeroed Pa, chosen unit, recording time and marker.'),
    ('CSV format', 'Choose "semicolon, decimal comma" for Swedish Excel. "Clear data" starts a new session.'),
], size=15)

# ---- 9. Troubleshooting -----------------------------------------------------------------------
s = frame('8  Troubleshooting')
rows = [('No COM port in the list', 'Install the CH340 driver (slide 10); try another USB cable or port.'),
        ('Upload: "not in sync" / "not responding"', 'Bootloader setting does not match the Nano (slide 12). Ours: board = nanoatmega328.'),
        ('Upload or connect: "Access denied"', 'Another program holds the port: close the web page, Serial Monitor or Arduino IDE.'),
        ('Connected, but no numbers', 'Wait 2 s after connecting (Nano restart); check the baud rate is 115200.'),
        ('Rejected or missing samples', 'Loose cable or USB hub; connect directly to the PC.'),
        ('Reading is not 0 when vented', 'Zero (Z) with the vessel open to the room air.'),
        ('Camera is black or "in use"', 'Close other video apps, then Start camera again.')]
tbl = s.shapes.add_table(len(rows) + 1, 2, L, TOP + Inches(0.3), Inches(12.3), Inches(5.4)).table
tbl.columns[0].width = Inches(4.6)
tbl.columns[1].width = Inches(7.7)
for ri, (a, b) in enumerate([('Problem', 'What to do')] + rows):   # row 0 = header
    for ci, val in enumerate((a, b)):
        cell = tbl.cell(ri, ci)
        cell.text = val
        f = cell.text_frame.paragraphs[0].runs[0].font
        f.name = FONT
        f.size = Pt(15)
        f.bold = (ri == 0 or ci == 0)                              # header row and problem column bold
        f.color.rgb = WHITE if ri == 0 else DARK
        cell.fill.solid()
        cell.fill.fore_color.rgb = TEAL if ri == 0 else (LIGHT if ri % 2 else WHITE)   # banded rows
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE

# ---- 10. CH340 driver (with troubleshooting) --------------------------------------------------------------------------
s = frame('9  USB driver (CH340)', 'Most Nano clones use a CH340 USB-to-serial chip. Windows usually installs it by itself.')
steps(s, L, TOP + Inches(0.5), Inches(7.4), Inches(5.6), [
    ('Plug the Nano in and open Device Manager', 'Right-click Start → Device Manager → Ports (COM & LPT).'),
    ('"USB-SERIAL CH340 (COMx)" listed?', 'Then the driver is already installed: note the COM number.'),
    ('Shown as "USB2.0-Serial" with a yellow triangle?', 'Download CH341SER.EXE from the chip maker WCH: wch-ic.com/downloads/CH341SER_EXE.html'),
    ('Run CH341SER.EXE and click INSTALL', 'Administrator rights are needed. Then unplug and re-plug the Nano.'),
    ('Check Device Manager again', 'It should now show "USB-SERIAL CH340 (COMx)". The COM number can change between USB sockets.'),
], size=17)
# Light info box on the right with the extra facts.
box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.3), TOP + Inches(0.5), Inches(4.5), Inches(5.2))
box.fill.solid()
box.fill.fore_color.rgb = LIGHT
box.line.color.rgb = RGBColor(0xC8, 0xD0, 0xD6)
box.adjustments[0] = 0.05             # small corner radius
text(s, Inches(8.6), TOP + Inches(0.7), Inches(4.0), Inches(4.9), [
    ('Good to know', {'bold': True, 'color': TEAL, 'size': 18}),
    ('Device Manager entry when it works:', {'size': 14, 'color': GREY, 'after': 2}),
    ('USB-SERIAL CH340 (COMx)', {'size': 15, 'bold': True, 'after': 2}),
    ('USB ID 1A86:7523', {'size': 13, 'color': GREY, 'after': 12}),
    ('Linux: driver built in (ch341). macOS: usually built in, otherwise WCH\'s CH34x driver.', {'bullet': True, 'size': 14}),
    ('Original Nanos with an FTDI chip install automatically.', {'bullet': True, 'size': 14}),
    ('No COM port at all? Try another cable: many USB cables only carry power.', {'bullet': True, 'size': 14}),
    ('In the web page, pick the port named "USB-SERIAL CH340".', {'bullet': True, 'size': 14}),
], size=14)

# ---- 11. Hardware (technical part, placed last for end users) ---------------------------
s = frame('10  The hardware', 'For the technician: Arduino Nano + Honeywell 40PC100G (0–100 psi gauge) analog pressure sensor, powered over USB')
picture(s, 'wiring.png', L, TOP + Inches(0.35), Inches(8.6), Inches(5.5))
steps(s, Inches(9.35), TOP + Inches(0.45), Inches(3.6), Inches(5.5), [
    ('Pressure tube to the vessel', 'From the sensor\'s pressure port to the vessel. "Gauge": the reading is relative to the room air.'),
    ('USB cable to the PC', 'Gives the sensor 5 V and carries the data (115200 baud, 50 samples/s, kPa).'),
    ('Camera to the PC', 'Any USB camera or webcam that shows the vessel or sample.'),
    ('Check the datasheet', 'Sensor pin numbers, pressure limits and media compatibility: see Honeywell 40PC datasheet.'),
], size=16)

# ---- 12. Uploading the firmware and the bootloader ----------------------------------------------
# Added after a real upload problem: the Nano's bootloader decides the upload
# speed, and PlatformIO's "board" setting must match it.
s = frame('11  Uploading the firmware', 'For the technician: PlatformIO in VS Code, click Upload (→) in the status bar')
steps(s, L, TOP + Inches(0.5), Inches(6.3), Inches(5.6), [
    ('Close the web page and the Serial Monitor', 'Only one program can use the COM port; a busy port gives "Access denied".'),
    ('Click Upload', 'There is one build (nano_sensor): it reads the 40PC100G on A0. Wait for "SUCCESS".'),
    ('"not in sync" or "programmer is not responding"?', 'The board setting does not match the bootloader: see the table.'),
], size=17)
tbl = s.shapes.add_table(5, 3, Inches(7.1), TOP + Inches(0.5), Inches(5.8), Inches(3.4)).table
tbl.columns[0].width = Inches(1.6)
tbl.columns[1].width = Inches(2.1)
tbl.columns[2].width = Inches(2.1)
boot = [('', 'Old bootloader', 'New bootloader'),
        ('Upload speed', '57600 baud', '115200 baud'),
        ('Found on', 'most clones, Nanos before 2018', 'Nanos since 2018'),
        ('platformio.ini', 'board = nanoatmega328', 'board = nanoatmega328new'),
        ('Our Nano', '✔ this one', '')]
for ri, row in enumerate(boot):
    for ci, val in enumerate(row):
        cell = tbl.cell(ri, ci)
        cell.text = val
        f = cell.text_frame.paragraphs[0].runs[0].font if val else None
        if f:
            f.name = FONT
            f.size = Pt(13)
            f.bold = (ri == 0 or ci == 0 or (ri == 4 and ci == 1))
            f.color.rgb = WHITE if ri == 0 else (TEAL if (ri == 4 and ci == 1) else DARK)
        cell.fill.solid()
        cell.fill.fore_color.rgb = TEAL if ri == 0 else (LIGHT if ri % 2 else WHITE)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
text(s, Inches(7.1), TOP + Inches(4.15), Inches(5.8), Inches(1.6), [
    'The bootloader is a small program on the Nano that receives new firmware for 1–2 s after each reset. '
    'The two kinds listen at different speeds, so the PC must use the right one. The firmware itself is the same.'],
    size=14, color=GREY)

prs.save(OUT)
print('saved', os.path.abspath(OUT), len(prs.slides), 'slides')
