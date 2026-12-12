# =============================================================================
# build_design_v2.py - builds docs/DESIGN_ver2.docx (design PROPOSAL, version 2)
# =============================================================================
#
# usage (from the repository root):
#     python tools/docs/build_design_v2.py
#
# Version 2 is a proposal, not built yet. It extends the working version 1
# (docs/DESIGN.docx, Arduino Nano, firmware presschamber-1.1.0) with:
#   * a galvanic O2 cell read by an ADS1115 16-bit ADC (0x48),
#   * TWO serial O2 sensors used at the same time: a Hummingbird Paracube
#     (5 V UART, Serial1, via a level shifter) and a PyroScience FDO2
#     (3.0 V UART, Serial2, driver reused from the AllFlusher project),
#   * a move from the Arduino Nano to a LilyGo T-Display S3 (ESP32-S3), and
#   * a new vessel pressure sensor: the Honeywell ABPMANV150PG2A3 (0-150 psi
#     gauge, 14-bit, I2C 0x28, 3.3 V), the same part AllFlusher uses for its
#     supply pressure, replacing the analog 40PC100G (which cannot be wired to
#     the 3.3 V ESP32-S3 without dividers and an extra ADC).
#
# The document reuses the house style of build_design.py through docxkit.py
# (fonts, colours, tables, callouts, TOC, footer). The two diagrams are
# rendered from docs/diagrams/system-overview-v2.svg and wiring-v2.svg with
# headless Edge, in the same way as in build_design.py.
#
# Sources of the figures quoted here:
#   * ADS1115: TI datasheet SBAS444E (Dec 2024), copied to
#     docs/datasheets/ADS1115_TI_SBAS444E.pdf (input impedance, noise tables,
#     PGA/MUX/DR codes, address pin).
#   * FDO2: PyroScience datasheet v21 (06/2025), erratum 6.2: UART is 3.0 V,
#     max 3.3 V (NOT 5 V tolerant); supply 3.3-5.0 V; 19200 8N1; ~1 s start-up.
#   * Hummingbird: public summaries of the Paracube Sprint manual (19200 8N1,
#     0/5 V levels, a reading every 10 ms). The full interface spec will be
#     supplied by the user later (chapter 11).
#   * Pin map and FDO2 driver: github.com/Teknosofen/AllFlusher,
#     firmware/display/include/PinConfig.h and src/FDO2_Sensor.cpp.
#
# All text lives in this file: edit it here and re-run instead of editing the
# .docx by hand. Word (COM) fills in the TOC and writes a PDF for checking
# to tools/docs/build/DESIGN_ver2.pdf.
# =============================================================================

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # find docxkit next to this script
from docxkit import (TEAL, MUTED, new_document, para, heading, page_break, numbered, bullets,
                     callout, table, figure, toc, footer, update_fields_with_word)

ROOT = Path(__file__).resolve().parents[2]                 # repository root
DIAGRAMS = ROOT / 'docs' / 'diagrams'                      # SVG sources
BUILD = Path(__file__).resolve().parent / 'build'          # rendered PNGs + PDF (git-ignored)
OUT = ROOT / 'docs' / 'DESIGN_ver2.docx'
EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
DATE = '2026-12-12'


def render_svg(name):
    """Render docs/diagrams/<name>.svg to tools/docs/build/<name>.png at 2x.

    Same approach as build_design.py: the Edge window gets exactly the SVG's
    width/height (read from the <svg> tag) so the screenshot has no margins,
    and Edge runs with a throw-away profile folder inside build/.
    """
    svg = DIAGRAMS / (name + '.svg')
    head = svg.read_text(encoding='utf-8')[:600]           # the <svg ...> tag is on the first line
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
PNG = {n: render_svg(n) for n in ('system-overview-v2', 'wiring-v2')}

d = new_document()
footer(d, 'Pressure chamber – Design description, version 2 (proposal)')

# ---- Cover page ---------------------------------------------------------------------------------
para(d, '', after=60)
para(d, '**Pressure chamber**', size=30, color=TEAL, after=4)
para(d, 'Vessel pressure and oxygen recorder with live camera overlay', size=14, color=MUTED, after=24)
para(d, '**Design description – version 2 (proposal)**', size=18, after=4)
para(d, 'Proposed firmware presschamber-2.0.0 · Web app 2.0.0 · Serial protocol 3', size=10, color=MUTED, after=2)
para(d, 'Date: ' + DATE, size=10, color=MUTED, after=2)
para(d, 'Created by **Teknosofen**', size=10, color=MUTED, after=30)
para(d, 'This document proposes version 2 of the pressure chamber recorder. Version 2 adds oxygen '
     'measurement in three ways at the same time: a galvanic O₂ cell read by a 16-bit ADS1115 ADC, a '
     'Hummingbird digital O₂ sensor and a PyroScience FDO2 optical O₂ sensor, each on its own serial '
     'port. Version 1, which is built and tested, is described in DESIGN.docx; everything in version 1 '
     'that is not mentioned here stays as it is.', color=MUTED)
callout(d, 'Note', 'Status on ' + DATE + ': **proposal, not built or tested.** ADS1115 figures are from '
        'the TI datasheet (docs/datasheets/ADS1115_TI_SBAS444E.pdf), FDO2 figures from the PyroScience '
        'datasheet v21. The Hummingbird interface is still to be confirmed (chapter 11).')
page_break(d)

toc(d)
page_break(d)

# ---- 1. What is new -------------------------------------------------------------------------------
heading(d, '1. What is new in version 2')
bullets(d, [
    '**Galvanic O₂ cell.** The cell gives a small voltage proportional to the oxygen partial pressure '
    '(pO₂): typically 10–12 mV in air (about 21 kPa O₂) and about 100–115 mV at 200 kPa O₂. An ADS1115 '
    'on its most sensitive range resolves about **0.015 kPa O₂**.',
    '**Two serial O₂ sensors, used at the same time.** A **Hummingbird** Paracube (5 V UART) on Serial1 '
    'and a **PyroScience FDO2** (3.0 V UART) on Serial2. The FDO2 driver is taken unchanged from the '
    'AllFlusher project.',
    '**A different microcontroller.** The Arduino Nano is replaced by a **LilyGo T-Display S3** '
    '(ESP32-S3), with the same pin map as AllFlusher. Chapter 3 explains why.',
    '**A digital pressure sensor.** The analog 40PC100G is replaced by a **Honeywell ABPMANV150PG2A3** '
    '(0–150 psi gauge, 14-bit, I²C, 3.3 V), the same part AllFlusher uses for its supply pressure. It '
    'connects to the same I²C bus, needs no dividers or extra ADC, does not depend on the USB voltage, '
    'and has about 10× finer steps than version 1.',
    '**Serial protocol 3** adds the cell voltage to the data line and a new line type for each serial '
    'sensor. The page shows the O₂ values as extra numbers and traces and writes them to the CSV.',
])
para(d, 'Unchanged: 50 Hz sampling, the camera overlay, recording, markers '
     'and the "nothing leaves the PC" principle.')

# ---- 2. Requirements --------------------------------------------------------------------------------
heading(d, '2. Requirements')
para(d, 'Requirements R1–R9 of version 1 still apply (see DESIGN.docx, chapter 1). Version 2 adds:')
table(d, ['ID', 'Requirement', 'How the design meets it'], [
    ['R10', 'Measure a galvanic O₂ cell from 0 to at least 200 kPa O₂ (about 0–115 mV)',
     'ADS1115, differential input, PGA ±0.256 V'],
    ['R11', 'O₂ cell resolution well below the cell\'s own accuracy (better than 0.1 kPa)',
     '7.8 µV per step ≈ 0.015 kPa O₂'],
    ['R12', 'Connect **two** serial O₂ sensors **at the same time**: a Hummingbird (5 V UART) and an '
     'FDO2 (3.0 V UART); other makes possible', 'Two hardware UARTs; level shifter for the 5 V sensor; '
     'Hummingbird text decoded by a page profile'],
    ['R13', 'Keep 50 Hz pressure sampling and a reading independent of the USB voltage',
     'Digital ABP sensor read once per 20 ms slot; its output does not depend on the supply'],
    ['R14', 'Calibrate the O₂ cell without special gases', 'One-point calibration in room air'],
    ['R15', 'Detect a missing or failing O₂ device', 'Status line reports each device; FDO2 status bits '
     'are passed on; the page shows "no data"'],
    ['R16', 'Reuse proven code where possible', 'FDO2 driver and pin map from AllFlusher'],
], [1.2, 8.3, 7.5])

# ---- 3. Choice of microcontroller -------------------------------------------------------------------------
heading(d, '3. Choice of microcontroller')
para(d, 'What the new parts need from the microcontroller:')
table(d, ['Need', 'What it takes'], [
    ['Two serial O₂ sensors at once', '**Two free hardware UARTs** besides the USB link to the PC'],
    ['FDO2', '**3.0 V logic** (max 3.3 V: 5 V on its RX pin damages it); polled with commands '
     '(#MRAW) about twice a second'],
    ['Hummingbird', '**5 V logic**; one text line about every 10 ms at 19200 baud'],
    ['ADS1115 and ABP pressure sensor', 'I²C (two buses), one short transfer each per 20 ms'],
    ['USB to the PC', 'A serial port that Web Serial can open, as in version 1'],
], [4.5, 12.5])
para(d, 'Computing power is not the problem. The constraints are the **number of UARTs** and the **mixed '
     'logic levels**.')
heading(d, '3.1 The candidates', 2)
table(d, ['Option', 'Free hardware UARTs', 'Logic level', 'Verdict'], [
    ['Arduino Nano (ATmega328P)', 'None (the only one carries USB)', '5 V', 'Not possible: two software '
     'UARTs cannot run side by side reliably'],
    ['Arduino Nano Every (ATmega4809)', 'One (Serial1 on D0/D1)', '5 V', 'Only one serial sensor at a time; '
     'the FDO2 needs level shifting on both lines; the FDO2 driver would need a rewrite (it uses '
     'ESP32-only serial functions and `String`)'],
    ['ESP32-C3', 'Two (USB has its own controller)', '3.3 V', 'Possible, but a new board and pin map, few '
     'spare pins'],
    ['**ESP32-S3: LilyGo T-Display S3**', '**Three; two free with USB CDC**', '**3.3 V**', '**Chosen**: '
     'the AllFlusher board, pin map and FDO2 driver are reused as they are'],
], [3.8, 3.6, 1.8, 7.8], size=9)
heading(d, '3.2 Decision', 2)
callout(d, 'Important', 'Use a **LilyGo T-Display S3** (ESP32-S3) with the **AllFlusher pin map**: I²C bus 0 on '
        'GPIO43/44 (ADS1115), I²C bus 1 on GPIO10/11 (ABP), Serial1 on GPIO17/18 (Hummingbird), Serial2 on GPIO12/13 (FDO2, exactly as in '
        'AllFlusher). The PC link is the board\'s native USB port (USB CDC).')
para(d, 'What this costs, and how the design pays for it:')
bullets(d, [
    '**The pins are 3.3 V and not 5 V tolerant.** The FDO2 fits directly. The Hummingbird gets a small '
    'two-channel level shifter (section 5.4).',
    '**The analog 40PC100G (0.5–4.5 V) cannot go to an ESP32 pin**, and the ESP32 ADC is not good '
    'enough. Instead of dividers and a second ADC, the pressure sensor becomes a digital **Honeywell ABP** '
    'on the I²C bus (section 5.3), with a driver already proven in AllFlusher.',
    '**A different USB connection.** The board uses native USB: no CH340 driver, no old/new bootloader '
    'question. The user manual\'s driver and upload sections must be rewritten.',
    '**Optional local display.** The board\'s screen could show pressure and O₂ without a PC (not a '
    'requirement; AllFlusher\'s display code shows how).',
])
para(d, 'A plain ESP32-S3-DevKitC-1 would work just as well with the same GPIO numbers; the T-Display S3 is '
     'chosen because it is already proven with these exact peripherals.')

# ---- 4. Big picture ---------------------------------------------------------------------------------
heading(d, '4. The big picture')
figure(d, PNG['system-overview-v2'], 17, 'Figure 1 – Version 2 overview. Blue parts are from version 1; '
       'green parts are new.')
para(d, 'The four sensors take their gas from the vessel. The ABP pressure sensor is connected by a tube, '
     'like the 40PC100G in version 1, and the galvanic cell sits in the vessel or a side port. The two digital sensors '
     'normally get a small sample flow (check their pressure ratings, chapter 11). The board reads all '
     'of them and sends one combined stream to the page over USB; the camera stays a separate USB '
     'device.')

# ---- 5. Hardware ------------------------------------------------------------------------------------
heading(d, '5. Hardware')
figure(d, PNG['wiring-v2'], 17, 'Figure 2 – Version 2 wiring on the T-Display S3, seen from the display '
       'side (P1 left, P2 right). Sensor pins by function only.')
heading(d, '5.1 Connections', 2)
table(d, ['From', 'To (T-Display S3 / nets)', 'Notes'], [
    ['ADS1115 VDD / GND', '3V3 / GND', '100 nF at the module; its pull-ups then go to 3V3'],
    ['ADS1115 ADDR', 'GND (solder a wire)', 'Address 0x48 (O₂ cell); never leave it open'],
    ['ADS1115 ALRT', 'Not connected', 'Comparator / ready output, not used'],
    ['O₂ cell + / −', 'AIN0 / AIN1, each via 1 kΩ; cell − also to GND', '1 µF film across AIN0–AIN1'],
    ['ABP pressure sensor VDD / GND', '3V3 / GND', '100 nF at the sensor (3.3 V version: the "3" at the '
     'end of the part number)'],
    ['ADS1115 SDA / SCL', 'GPIO43 / GPIO44 (I²C bus 0, `Wire`)', '400 kHz; the module\'s own pull-ups'],
    ['ABP SDA / SCL', 'GPIO10 / GPIO11 (I²C bus 1, `Wire1`)', '400 kHz; address 0x28; **4.7 kΩ pull-ups '
     'to 3V3** on both lines (the ABP has none)'],
    ['ABP GND', 'P1 GND (top pin)', 'All wires soldered to the header pins; the 4-pin JST is not used'],
    ['Hummingbird TX / RX', 'Level shifter HV → GPIO18 / GPIO17 → HV', 'LV = 3V3, HV = 5V'],
    ['FDO2 TX', 'GPIO13 (Serial2 RX)', 'Direct'],
    ['FDO2 RX', 'GPIO12 (Serial2 TX) via 1 kΩ', 'Never 5 V on this pin'],
    ['FDO2 / Hummingbird supply', '5V (FDO2: 3.3–5.0 V) / per its manual', 'Check the current'],
], [4.6, 6.4, 6.0])
callout(d, 'Warning', 'As in version 1, connections are given **by function only**. Take pin numbers and '
        'connectors of the ABP, the O₂ cell, the Hummingbird and the FDO2 from their own datasheets, '
        'and check the 5V and 3V3 header pins in the T-Display S3 pinout, before wiring.')
heading(d, '5.2 Galvanic O₂ cell on the ADS1115', 2)
para(d, 'The ADC is an **Adafruit ADS1115 breakout, product 1085** (STEMMA QT / Qwiic version, 2.0–5.5 V). '
     'Its pins are VDD, GND, SCL, SDA, ADDR, ALRT and A0–A3; it has 10 kΩ pull-ups on SDA and SCL to its own supply, so powering it from 3V3 keeps the I²C '
     'bus at 3.3 V. The **ADDR pin selects the I²C address** (TI datasheet, table 7-2):')
table(d, ['ADDR connected to', 'Address', 'Use here'], [
    ['**GND**', '**0x48**', '**Used**: the firmware default (as in the Adafruit library)'],
    ['VDD', '0x49', 'For a second ADS1115 on the same bus'],
    ['SDA', '0x4A', 'Avoid: the datasheet needs extra SDA hold time when SDA is the address'],
    ['SCL', '0x4B', 'Possible for a fourth device'],
], [4.0, 2.5, 10.5])
bullets(d, [
    '**Solder ADDR to GND with a wire** and leave any address-jumper pads on the board unbridged. The '
    'address is read from the pin, and a floating pin gives an undefined address.',
    '**No clash with the ABP:** the ABP (0x28) is on the other I²C bus, so any of the four addresses '
    'would work; 0x48 is simply the default.',
    '**Check at start-up:** the firmware reads back the config register at 0x48 and reports '
    '`o2cell=none` if nothing answers, which usually means a wrong or loose ADDR wire.',
    '**ALRT** stays unconnected: the comparator is switched off (COMP_QUE = 11) and the firmware reads '
    'the conversion register instead.',
])
para(d, 'A galvanic cell is a small battery whose current, and so the voltage across its built-in load '
     'resistor, is proportional to pO₂. It needs no supply. With 10–12 mV at 21 kPa the sensitivity is '
     '**0.48–0.57 mV per kPa O₂**, and 200 kPa O₂ gives about 95–115 mV (about 125 mV for a new cell at the '
     'top of the tolerance). Running the ADS1115 at 3.3 V instead of 5 V changes nothing for this small '
     'signal.')
table(d, ['ADS1115 setting or property (datasheet SBAS444E)', 'Value'], [
    ['Input', 'Differential AIN0 − AIN1 (MUX = 000)'],
    ['Full-scale range (PGA)', '**±0.256 V** (PGA = 101): the most sensitive range, about 2× headroom at 200 kPa'],
    ['Step size (1 LSB)', '7.8125 µV ≈ **0.014–0.016 kPa O₂**'],
    ['Noise', '7.81 µV rms (1 LSB); 1 LSB peak-to-peak up to 64 SPS'],
    ['Data rate', '**64 SPS**, continuous conversion (DR = 011)'],
    ['Config register (0x01)', '**0x0A63** (comparator off)'],
    ['Differential input impedance', '710 kΩ on this range'],
    ['Gain error / drift', '0.01 % typical / 7 ppm/°C'],
], [8.0, 9.0])
bullets(d, [
    '**Cell minus to GND:** neither ADC pin may go below GND − 0.3 V; a floating cell could drift there.',
    '**Input loading:** with 7 kΩ or less (cell plus filter) the 710 kΩ input costs under 1 %, a fixed '
    'gain error that the air calibration removes. No buffer amplifier is needed.',
    '**64 SPS:** the cell responds in seconds, so faster conversions only add noise; a fresh value is '
    'ready every 15.6 ms, i.e. in every 20 ms slot.',
    '**AIN2/AIN3** are free for a second cell (a common redundancy check).',
])
heading(d, '5.3 Pressure: Honeywell ABP on I²C', 2)
para(d, 'The vessel pressure is measured by a **Honeywell ABPMANV150PG2A3**, the part AllFlusher uses for '
     'its supply pressure, on its own I²C bus (bus 1, GPIO10/11), as in AllFlusher. It is calibrated and temperature compensated inside, and sends the pressure as a '
     'number over I²C, so its reading does not depend on the supply voltage.')
table(d, ['Property', 'ABPMANV150PG2A3 (as used in AllFlusher)'], [
    ['Range', '**0–150 psi gauge** (0–1034 kPa): more headroom than the 100 psi 40PC100G'],
    ['Supply', '**3.3 V** version: connects directly to the ESP32-S3'],
    ['Interface', 'I²C, **address 0x28**, on bus 1 (`Wire1`, GPIO10/11); the ADS1115 has bus 0 to itself'],
    ['Output', '14 bits, 10–90 % transfer function: 1638 counts at 0 psi, 14 746 at 150 psi'],
    ['Conversion', '`P = (counts − 1638) × 150 / 13107.2` psi × 6.89476 = kPa'],
    ['Resolution', '≈ **0.08 kPa** per count (version 1: 0.84 kPa per ADC step)'],
    ['Read', 'The sensor measures continuously; one 2-byte read, no command'],
    ['Status bits (top 2 bits)', '00 valid, 10 stale (no new value since the last read), 01 command mode, '
     '11 fault'],
], [4.2, 12.8])
bullets(d, [
    '**Driver:** `SensorReader::readABPPressure()` from AllFlusher, unchanged. A stale result keeps the '
    'last value; a fault, or counts outside 1500–14 900, fails the read.',
    '**Plausibility, as in version 1:** a failed read means nothing is sent for that slot, so the page '
    'sees a sequence gap instead of a false zero.',
    '**Gauge reference:** the sensor reads against room air, like the 40PC100G. Keep its reference side '
    'open to the room.',
    '**Check before ordering:** the letters after "ABP" give package, port and media options. Check in '
    'the Honeywell datasheet that the port fits your tubing and that the media rating suits the gas '
    '(humidity, raised O₂).',
    '**Higher resolution, if ever needed:** AllFlusher\'s driver also supports the 24-bit ABP2 '
    '(ABP2DSNT150PG2A3XX, same address) with a build switch (`SUPPLY_SENSOR`).',
])
heading(d, '5.4 Serial port 1: Hummingbird (5 V)', 2)
table(d, ['Property', 'Hummingbird Paracube Sprint (to be confirmed)'], [
    ['Signalling', 'UART, NRZ, **0 and 5 V levels**, full duplex, no handshaking'],
    ['Settings', '**19200 baud, 8N1**'],
    ['Data', 'ASCII text, one reading about every **10 ms**'],
    ['During the start-up check', 'Each line contains only "S"'],
    ['Pressure compensation', 'Variants without it report O₂ referred to 100 kPa'],
], [5.0, 12.0])
bullets(d, [
    '**Level shifter:** a two-channel BSS138 module (LV = 3V3, HV = 5V). Its 10 kΩ pull-ups are fast '
    'enough for 19200 baud. A resistor divider would do for the sensor\'s TX alone, but the shifter also '
    'lifts the ESP32\'s 3.3 V TX to a clean 5 V for the sensor.',
    '**Firmware:** Serial1 receives continuously. The firmware forwards the newest complete line once per '
    '20 ms slot; the page decodes it with a sensor profile (chapter 8). When the full interface '
    'specification arrives, a firmware decoder can be added in the same way as for the FDO2.',
    '**Other makes** on this port: the baud rate is a firmware setting; 3.3 V sensors can bypass the '
    'shifter; RS-232 sensors (±12 V) need an RS-232 transceiver such as a MAX3232 module instead.',
])
heading(d, '5.5 Serial port 2: PyroScience FDO2 (3.0 V)', 2)
table(d, ['Property', 'FDO2 (datasheet v21)'], [
    ['Interface', 'UART, **3.0 V levels, max 3.3 V**; 5 V on RX damages the sensor (erratum 6.2)'],
    ['Settings', '19200 baud, 8N1, no handshake'],
    ['Supply', '3.3–5.0 V DC; readings are invalid below 3.3 V'],
    ['Start-up', 'About 1 s before it answers commands'],
    ['Measuring range', '0–1000 hPa pO₂ typical, **0–2000 hPa maximum**: 200 kPa O₂ is at the top of its range'],
    ['Pressure limits', 'Maximum absolute pressure 20 bar; **maximum differential pressure 3 bar** '
     '(membrane side against the vented back side)'],
    ['Supply current', 'About 8 mA standby, 40 mA peak (higher inrush at power-up)'],
    ['Connector', 'Molex 560020-0420 (pin assignment: see the datasheet)'],
    ['Measurement', 'Command/response: #MOXY or #MRAW (pO₂, temperature, status, ambient pressure, humidity)'],
], [4.0, 13.0])
bullets(d, [
    '**Direct connection** to GPIO12/13 as in AllFlusher, with a **1 kΩ series resistor** in the line to '
    'the FDO2\'s RX: the ESP32\'s high level (≈ 3.3 V) sits right at the FDO2\'s maximum, and the '
    'resistor limits any current if the 3.3 V rail is a little high.',
    '**Supply from 5V**, well inside its range and away from the 3.3 V lower limit.',
    '**Driver:** `FDO2_Sensor` from AllFlusher, unchanged: `begin(19200, 13, 12)` on Serial2, and the '
    'non-blocking `startMeasurementAsync()` / `isResponseReady()` / `getAsyncResult()` polled at 2 Hz '
    'as in AllFlusher\'s `pollFDO2()`. Its calibration commands write the sensor\'s flash and are not '
    'used by the page.',
])
heading(d, '5.6 Power', 2)
para(d, 'Everything is supplied from the PC\'s USB port. 5V feeds the FDO2, the level shifter\'s HV side '
     'and (if it is a 5 V type) the Hummingbird; 3V3 from the board\'s regulator feeds the ADS1115, the '
     'ABP pressure sensor and the shifter\'s LV side. Add up the sensors\' supply currents from their datasheets '
     '(the paramagnetic Hummingbird may need the most) plus the board itself. If the total approaches the '
     'USB port\'s limit (500 mA on USB 2.0), use a powered USB hub or a separate 5 V supply with a common '
     'ground.')

# ---- 6. Firmware ------------------------------------------------------------------------------------
heading(d, '6. Firmware (presschamber-2.0.0, ESP32-S3)')
para(d, 'PlatformIO env `t_display_s3` (platform espressif32, board lilygo-t-display-s3, Arduino '
     'framework, `ARDUINO_USB_CDC_ON_BOOT=1` so that `Serial` is the native USB port), as in AllFlusher. '
     'The structure of version 1 is kept: a fixed 20 ms slot timed by deadlines, with skipped slots '
     'still counted in the sequence number.')
heading(d, '6.1 Tasks', 2)
table(d, ['Task', 'Rate', 'Work'], [
    ['Sampling task (high priority)', 'Every 20 ms (`vTaskDelayUntil`)', 'ABP: one 2-byte read → kPa. '
     'ADS1115: read the latest result → mV. Send the data line. Forward the newest Hummingbird line, '
     'if any.'],
    ['Serial1 reader', 'Every loop pass', 'Collect Hummingbird characters into a line buffer; keep the '
     'newest complete line'],
    ['FDO2 poll', '2 Hz', 'AllFlusher\'s asynchronous #MRAW cycle; send an FDO2 line when a result arrives'],
    ['Status', '1 Hz', 'Status line, device health, LED/display'],
], [4.0, 3.5, 9.5])
bullets(d, [
    '**Timing budget per 20 ms slot:** ABP and ADS1115 reads well under 1 ms together, formatting and '
    'output about 1 ms: most of the slot is free. The serial sensors are received by the UART '
    'hardware and driver buffers in the background and do not compete for time.',
    '**Start-up:** the ADS1115 is configured and read back, and the ABP is test-read; a missing device is reported in the status '
    'line and its fields are left empty. The FDO2 is given its 1 s start-up before the first command.',
    '**USB load:** about 50 data lines, up to 50 Hummingbird lines and 2 FDO2 lines per second, roughly '
    '5 kB/s. Native USB is far faster than the 115200 baud of version 1.',
    'Floats are printed with `snprintf("%.2f")`, which works on the ESP32 (the AVR `dtostrf` workaround '
    'is no longer needed).',
])

# ---- 7. Protocol 3 ------------------------------------------------------------------------------------
heading(d, '7. Serial protocol 3')
para(d, 'Protocol 3 extends protocol 2 and keeps its rules: a checksum on every line (XOR of the '
     'characters between the first character and `*`, as two hex digits) and a sequence number linking '
     'every line to a sample slot.')
table(d, ['Line', 'Format and example'], [
    ['Data, 50 per second', '`$<seq>,<ms>,<kPa>,<cell mV>*<CS>`, e.g. `$3901,39026,19.00,11.482*2F`. The mV '
     'field is empty if the ADS1115 is missing.'],
    ['Serial port 1, up to 50 per second', '`@1,<seq>,<text>*<CS>`: the newest Hummingbird line, as text'],
    ['Serial port 2, about 2 per second', '`@2,<seq>,<pO2 hPa>,<temp °C>,<status hex>,<p mbar>,<RH %>*<CS>`: '
     'the decoded FDO2 result'],
    ['Status, once per second', '`# fw=presschamber-2.0.0 proto=3 mode=sensor unit=kPa rate=50 '
     'sensor=ABP150PG p=ok o2cell=ok s1=raw,19200,ok s2=fdo2,ok*<CS>`'],
], [4.0, 13.0])
bullets(d, [
    '**Text safety:** before forwarding, the firmware replaces `*`, `$`, `@`, `#` and non-printable '
    'characters with `_` and cuts the text at 48 characters.',
    '**Device state:** `none` (not found at start), `ok`, or `lost` (nothing for 2 s) for each device, '
    'including the pressure sensor (`p`).',
    '**Compatibility:** version 1 pages reject 4-field data lines, so firmware and page are updated '
    'together. The version 2 page also accepts protocol 2 (no O₂ fields), so it still works with a '
    'version 1 Nano.',
])

# ---- 8. Web app ---------------------------------------------------------------------------------------
heading(d, '8. Web app changes (2.0.0)')
bullets(d, [
    '**O₂ cell panel:** live mV, pO₂ in kPa (or %O₂ at the current pressure), and **Calibrate in air**.',
    '**Hummingbird panel (port 1):** a **sensor profile** list (Hummingbird, written from its manual; '
    '"Generic: first number in the line" with a chosen unit; a custom regular expression), the latest '
    'raw line and the decoded value. Start-up lines ("S") show as "warming up".',
    '**FDO2 panel (port 2):** pO₂, temperature, ambient pressure and humidity, with status bits shown in '
    'plain words (fatal errors in red), using the bit meanings from the AllFlusher driver.',
    '**Overlay:** each O₂ value can be shown next to the pressure, with an optional second trace.',
    '**CSV:** new columns `o2cell_mV`, `pO2_cell_kPa`, `s1_raw`, `s1_value`, `fdo2_pO2_hPa`, '
    '`fdo2_temp_C`, `fdo2_status`; the slow serial values are repeated on each row until a new one '
    'arrives, with the age in ms. Calibration factor, air pressure and profile go in the header.',
    '**Cross-checks** (chapter 9): a warning when the O₂ readings disagree by more than a set limit.',
    'Settings are stored under a new localStorage key (`pressChamber.v2`).',
])

# ---- 9. Calibration ---------------------------------------------------------------------------------------
heading(d, '9. Calibration and cross-checks')
heading(d, '9.1 Galvanic cell: one point in air', 2)
para(d, 'A galvanic cell gives close to 0 mV without oxygen, so one point is enough. With the vessel '
     'open to room air:')
numbered(d, [
    'Enter the barometric pressure, or take it from the FDO2, which measures ambient pressure.',
    'pO₂ in air = 0.2095 × barometric pressure, about 21.2 kPa (dry air; humidity lowers it slightly).',
    'Wait until the mV value is steady and press **Calibrate in air**: k = mV ÷ pO₂ in air.',
    'From then on pO₂ = mV ÷ k. The factor and the date are stored and written to the CSV.',
])
para(d, 'Recalibrate at the start of each session: the cell output falls slowly over its life and '
     'changes with temperature. The FDO2 and the Hummingbird are factory calibrated; the page does not '
     'recalibrate them.')
heading(d, '9.2 Cross-checks', 2)
bullets(d, [
    '**Against pressure.** With air in the vessel, pO₂ should be 0.2095 × (gauge pressure + barometric '
    'pressure). This checks each O₂ reading against the pressure sensor during every compression of air.',
    '**Between the O₂ sensors.** Three independent principles (galvanic, paramagnetic, optical) should '
    'agree within their tolerances, once each sensor\'s pressure reference is taken into account (the '
    'Hummingbird may report O₂ referred to 100 kPa).',
])

# ---- 10. Design decisions -----------------------------------------------------------------------------------
heading(d, '10. Design decisions')
table(d, ['Decision', 'Reason'], [
    ['ESP32-S3 (T-Display S3) instead of the Nano', 'Two free hardware UARTs; 3.3 V suits the FDO2; '
     'reuses the AllFlusher board, pin map and FDO2 driver'],
    ['Not the Nano Every', 'Only one free UART: both serial sensors at once is a requirement'],
    ['Level shifter only on the Hummingbird', 'The only 5 V logic device; the FDO2 is a 3 V device'],
    ['1 kΩ in the line to the FDO2 RX', 'The ESP32 high level is at the FDO2\'s 3.3 V maximum'],
    ['Honeywell ABP (I²C) instead of the analog 40PC100G', 'No dividers or second ADC; 3.3 V; not '
     'affected by the USB voltage; same part and driver as AllFlusher; 150 psi gives headroom'],
    ['ABP on its own I²C bus (GPIO10/11)', 'Straight wiring on the free left header, as AllFlusher; '
     'keeps the O₂ ADC bus quiet; needs two 4.7 kΩ pull-ups'],
    ['ADS1115: ±0.256 V, differential, 64 SPS', 'Best resolution with about 2× headroom; low noise'],
    ['FDO2 decoded in the firmware', 'A proven driver exists; it needs commands, not just listening'],
    ['Hummingbird text forwarded; decoded in the page', 'Works before the specification is known; other '
     'makes need only a new profile'],
    ['Protocol 3 extends protocol 2', 'Same checks (checksum, sequence); the page still reads protocol 2'],
], [7.0, 10.0])

# ---- 11. Open questions --------------------------------------------------------------------------------------
heading(d, '11. Open questions and risks')
table(d, ['Item', 'Action'], [
    ['Hummingbird interface: message format, commands, supply, connector', 'User supplies the specification; '
     'then write its page profile (or a firmware decoder)'],
    ['Pressure ratings of the Hummingbird and the O₂ cell', 'From their datasheets; use a sample '
     'line and restrictor where the vessel pressure is too high'],
    ['FDO2 mounting: max 3 bar differential, 20 bar absolute; range up to 2000 hPa pO₂', 'Mount so the vented back side is not more than 3 bar from the membrane side'],
    ['Supply currents of all sensors', 'Add up and compare with the USB port; use a hub or 5 V supply if needed'],
    ['T-Display S3 5V and 3V3 header pins', 'Check the board pinout; confirm 5V carries USB VBUS'],
    ['ABP part options (port, media) for the vessel gas', 'Check against the Honeywell datasheet before '
     'ordering'],
    ['New pressure sensor (40PC100G → ABP)', 'Compare against version 1 on the bench (chapter 12)'],
    ['Pressure transients on the O₂ sensors (filling, venting)', 'Expect short spikes; consider a display filter'],
], [7.5, 9.5])
callout(d, 'Warning', 'Raised oxygen partial pressure increases fire risk. Keep oil and grease out of the '
        'vessel, sample lines and fittings, and use materials rated for oxygen service.')

# ---- 12. Verification plan --------------------------------------------------------------------------------
heading(d, '12. Verification plan')
table(d, ['Test', 'Pass criterion'], [
    ['Build t_display_s3 firmware 2.0.0', 'Builds; RAM and flash within limits'],
    ['Pressure: compare with the version 1 Nano on the same vessel', 'Agree within the two sensors\' '
     'tolerances; 50 Hz, 0 missing samples'],
    ['ABP with the vessel vented', 'Reads about 0 kPa; status 00; no stale-value warnings at 50 Hz'],
    ['ADS1115 input shorted', 'Reads 0 ± 2 LSB (±16 µV)'],
    ['ADS1115 with a known source (e.g. 100.0 mV)', 'Within 0.2 %'],
    ['O₂ cell in room air, then air compressed in the vessel', 'pO₂ follows 0.2095 × absolute pressure '
     'within the cell\'s tolerance'],
    ['Hummingbird and FDO2 connected **at the same time**', 'Both forwarded/decoded continuously, 0 rejected '
     'lines, 50 Hz data unaffected'],
    ['One serial sensor unplugged during a session', 'Status shows lost within 2 s; everything else unaffected'],
    ['Page with a version 1 Nano (protocol 2)', 'Works as version 1; O₂ panels show "no data"'],
], [8.5, 8.5])
para(d, 'References: Texas Instruments, ADS111x datasheet SBAS444E (December 2024), in '
     'docs/datasheets/ADS1115_TI_SBAS444E.pdf · PyroScience, FDO2 datasheet v21 (06/2025), in docs/datasheets/FDO2_PyroScience_DataSheet_v21.pdf · '
     'AllFlusher repository (Teknosofen): PinConfig.h, FDO2_Sensor.cpp, SensorReader.cpp (ABP).', color=MUTED, before=12)

d.save(OUT)
pages = update_fields_with_word(OUT, BUILD / 'DESIGN_ver2.pdf')
print('wrote', OUT, '-', pages, 'pages' if pages else '(open in Word and update fields)')
