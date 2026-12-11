# PressChamber

Records the pressure in a small pressure vessel and shows it live on top of a camera image.
An Arduino Nano reads a Honeywell **40PC100G** analog pressure sensor (0–100 psi gauge) and
streams the values over USB to a single-file web page. The page overlays the pressure (number +
scrolling trace) on the camera image, records the combination as a video and saves the raw data
as CSV.

Sister project of [SandelinsEarPressure](https://github.com/Teknosofen/SandelinEarPress). It uses
the same Nano pins, the same 50 Hz sampling and the same serial protocol; only the sensor, the
units and the event marker differ.

```
platformio.ini                    build settings (one environment: nano_sensor)
src/main.cpp                      Nano firmware
web/press_chamber_recorder.html   the PC side (open in Chrome or Edge)
docs/wiring.svg                   wiring diagram
docs/                             manual, slides, design description, diagrams (see Documentation)
tools/                            scripts that rebuild the slides and Word documents
```

## Quick start

1. Open this folder in VS Code (PlatformIO IDE extension installed).
2. Plug in the Nano. If Windows doesn't find it, install the CH340 driver (see below).
3. Wire the sensor (below), then click **Upload** (environment **nano_sensor**, the only one).
4. Open `web/press_chamber_recorder.html` in Chrome or Edge, click **Connect sensor** and pick
   *USB-SERIAL CH340*. The pressure appears live, about 0 kPa with the vessel vented.

## Wiring – Arduino Nano + 40PC100G

Diagram: [docs/wiring.svg](docs/wiring.svg). Same Nano pins as SandelinsEarPressure.

| Nano pin | Connects to |
|---|---|
| 27 (+5V) | Sensor **Vs**, with 100 nF to GND close to the sensor |
| 19 (A0)  | Sensor **Vout** through 1 kΩ, with 1 µF from A0 to GND |
| 29 (GND) | Sensor **GND** |
| 18 (AREF) | not connected (the ADC uses the 5 V supply as reference: ratiometric) |

**Take the sensor's pin numbers from the Honeywell 40PC datasheet; they are not given here.**
Also check the pressure limits (proof/burst) and media compatibility for your vessel before
pressurising.

Sensor port → pressure tube → vessel. "G" means gauge: the reading is relative to the surrounding
air, and the sensor cannot measure vacuum.

### Uploading and the bootloader

Every Nano has a small **bootloader** at the top of its flash. When the PC opens the port, the
USB chip's DTR line resets the Nano; the bootloader then listens for an upload for 1–2 s
before starting the firmware. That is also why data start 1–2 s after connecting the page.

There are two bootloaders, and they listen at different speeds:

| | Old (ATmegaBOOT) | New (Optiboot) |
|---|---|---|
| Upload speed | 57600 baud | 115200 baud |
| Found on | most clone Nanos, Arduino Nanos before 2018 | Arduino Nanos since 2018, some newer clones |
| `board` in `platformio.ini` | `nanoatmega328` **(this project's setting)** | `nanoatmega328new` |
| Arduino IDE processor | "ATmega328P (Old Bootloader)" | "ATmega328P" |

Our Nano has the **old** bootloader. With the wrong setting the two sides talk at different
speeds and avrdude reports `stk500_getsync(): not in sync: resp=0x00` or
`programmer is not responding`; switch `board` and upload again. Once running, the firmware is
the same with either bootloader (the new one only leaves 1.5 KB more flash).

Upload checklist, if it fails:
1. **Port busy** ("Access denied" / PermissionError): close the web page and the Serial Monitor.
2. **Not in sync / not responding:** wrong bootloader setting, see above.
3. **No COM port:** CH340 driver missing (below), or a charge-only USB cable.

### USB driver for the Nano (CH340)

Most Nano clones use a **CH340** USB-to-serial chip.

1. Plug in the Nano and open **Device Manager** (right-click Start) → **Ports (COM & LPT)**.
2. **USB-SERIAL CH340 (COMx)** listed → the driver is installed (Windows 10/11 usually does this
   automatically).
3. Shown as **USB2.0-Serial** with a yellow warning under *Other devices* → download
   **CH341SER.EXE** from WCH: <https://www.wch-ic.com/downloads/CH341SER_EXE.html>, run it, click
   **INSTALL** (administrator rights), then unplug and re-plug the Nano.

Linux has the driver built in (`ch341`). On macOS install WCH's *CH34x* driver if the board is not
found. No device at all? Try another USB cable; many only carry power.

## Using the page

- **Sensor sends** is set automatically from the firmware (kPa). **Show as** picks the display
  unit: kPa, bar, mbar, psi, Pa, hPa, mmHg or cmH2O. The CSV always contains Pa as well.
- **Zero now** (button or **Z** key) only while the vessel is vented to the air. Auto-zero on connect
  is **off** by default here, because the vessel may already be pressurised when you connect.
- **Mark event** (button or **M** key) adds a numbered marker (*Event 1*, *Event 2*, …). It shows
  as a dashed line in the video trace and the session chart, and in the CSV `marker` column.
- **Start recording** saves the video area (camera + overlay) as MP4/WebM. **Snapshot** saves a
  PNG. **Save CSV** saves all samples with a header describing the session.
- **Video delay** shifts the overlay so pressure changes line up with the (lagging) camera image.
- Pick the camera in the **Camera** list; a laptop's built-in webcam is often the default.

## Serial format (protocol 2)

```
$<seq>,<ms>,<pressure_kPa>*<CS>                                                     data, 50 Hz
# fw=presschamber-1.1.0 proto=2 mode=sensor unit=kPa rate=50 sensor=40PC100G*<CS>   status, once per second
```

`CS` = XOR of all characters between the first character and `*`, as two hex digits. `seq`
counts every sample slot, so the page detects missing samples. The page stores data only after
the first status line, and reads the unit from it. `mode=` is always `sensor` (there is no
simulator in the firmware or the page); the field is kept for compatibility with the sister project.

## Specifications (approximate)

| | |
|---|---|
| Range | 0–100 psi gauge = 0–689.5 kPa = 0–6.9 bar |
| Sample rate | 50 Hz, each sample the mean of 64 ADC conversions |
| Resolution | 1 ADC step ≈ 0.84 kPa; ≈ 0.1–0.2 kPa after averaging |
| Accuracy | set by the sensor's offset and span tolerances (see datasheet); zeroing removes the offset |

## Troubleshooting

- **No COM port / "USB2.0-Serial" with a warning:** install the CH340 driver (above).
- **Upload fails, port busy:** close the web page or the Serial Monitor first; only one program
  can hold the port.
- **Upload fails with "not in sync" / "programmer is not responding":** bootloader mismatch;
  see *Uploading and the bootloader*.
- **No data or garbage:** the page's baud rate must be 115200.
- **Data start 1–2 s after connecting:** normal; opening the port resets the Nano.
- **Reading not 0 with the vessel vented:** press **Z** (zero).
- **"Rejected" or "missing" samples under Sensor → Link:** loose cable or USB hub; connect
  directly to the PC.
- **Camera black or "in use":** close other programs using the camera, then Start camera again.

## Documentation

| File | What it is |
|---|---|
| [docs/User_Manual.docx](docs/User_Manual.docx) | Operator manual: set-up, the screen, recording, settings, troubleshooting |
| [docs/User_Guide_Slides.pptx](docs/User_Guide_Slides.pptx) | Slide guide with screenshots of every part of the page |
| [docs/DESIGN.docx](docs/DESIGN.docx) | Design description with diagrams: how it works and why |
| [docs/DESIGN.md](docs/DESIGN.md) | Detailed technical reference (firmware, web app, protocol) |
| [docs/diagrams/](docs/diagrams/) | System overview, firmware loop and web-app data flow as SVG + editable draw.io |
| [docs/wiring.svg](docs/wiring.svg) | Wiring diagram |

The slides and Word documents are generated: edit the scripts, not the files. From the
repository root (needs Node, Python with `python-docx` and `python-pptx`, Edge, and Word for the
table of contents):

```
node tools/slides/capture.js sensor      # screenshots of the page (fake serial port + camera)
python tools/slides/crop.py              # panel crops + wiring.png
python tools/slides/build_deck.py        # docs/User_Guide_Slides.pptx
python tools/docs/build_manual.py        # docs/User_Manual.docx
python tools/docs/build_design.py        # docs/DESIGN.docx (renders docs/diagrams/*.svg)
```
