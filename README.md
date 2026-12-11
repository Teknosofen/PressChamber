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
platformio.ini                    build settings (nano_simulate / nano_sensor)
src/main.cpp                      Nano firmware
web/press_chamber_recorder.html   the PC side (open in Chrome or Edge)
docs/wiring.svg                   wiring diagram
```

## Quick start

1. Open this folder in VS Code (PlatformIO IDE extension installed).
2. Plug in the Nano. If Windows doesn't find it, install the CH340 driver (see below).
3. Select the **nano_simulate** environment (status bar, bottom) and click **Upload**.
4. Open `web/press_chamber_recorder.html` in Chrome or Edge, click **Connect sensor** and pick
   *USB-SERIAL CH340*. A fake fill / hold / vent cycle (0 → 300 kPa) repeats every 30 s, with
   red SIMULATED warnings.
5. Wire the sensor, switch to **nano_sensor** and upload again.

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

If the upload fails with "not in sync", the Nano has the new bootloader: change `board` in
`platformio.ini` to `nanoatmega328new`.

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
- **Zero** (button or **Z** key) only while the vessel is vented to the air. Auto-zero on connect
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
# fw=presschamber-1.0.0 proto=2 mode=sensor unit=kPa rate=50 sensor=40PC100G*<CS>   status, once per second
```

`CS` = XOR of all characters between the first character and `*`, as two hex digits. `seq`
counts every sample slot, so the page detects missing samples. The page stores data only after
the first status line, and reads the unit and mode (`sensor` / `simulate`) from it.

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
- **No data or garbage:** the page's baud rate must be 115200.
- **Data start 1–2 s after connecting:** normal; opening the port resets the Nano.
- **Reading not 0 with the vessel vented:** press **Z** (zero).
- **"Rejected" or "missing" samples under Sensor → Link:** loose cable or USB hub; connect
  directly to the PC.
- **Camera black or "in use":** close other programs using the camera, then Start camera again.
