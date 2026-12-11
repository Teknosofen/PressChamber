# PressChamber – Design description

| | |
|---|---|
| Firmware | `src/main.cpp`, version **presschamber-1.1.0** |
| Web app | `web/press_chamber_recorder.html`, version **1.1.0** (released 2026-12-11) |
| Serial protocol | **2** |
| Date | 2026-12-11 |
| Author | Teknosofen |

Related documents: [README.md](../README.md) (quick start, wiring, CH340 driver, troubleshooting),
[wiring.svg](wiring.svg) (wiring diagram), `docs/diagrams/` (diagrams as SVG and editable
draw.io files). Sister project: SandelinsEarPressure, which uses the same protocol and the same
page architecture.

---

## 1. Purpose and scope

The system records the **pressure in a small pressure vessel** while it is filled, held and
vented. At the same time it shows a **live camera image** of the vessel or the test object. The
pressure (number and scrolling trace) is drawn on top of the camera image, so the operator sees
what happens and the pressure that caused it in one picture. The picture can be recorded as
video, and the numbers exported as CSV.

It is a bench / laboratory tool. It is not a safety device: it does not limit or relieve
pressure, and the sensor's proof and burst pressures must be checked against the vessel
separately (see README).

### 1.1 Requirements the design is built around

| ID | Requirement | Met by |
|---|---|---|
| R1 | Sample vessel pressure (0–100 psi gauge) at 50 Hz with accurate sample timing | Firmware fixed-rate loop, 50 Hz, device timestamps (§3.4) |
| R2 | Reading independent of the loosely regulated USB 5 V | Ratiometric sensor read with the ADC referenced to AVCC (§3.3) |
| R3 | Overlay pressure on the live camera image, time-aligned | Canvas compositing with adjustable video delay (§4.6) |
| R4 | Record the combined picture | `canvas.captureStream` + `MediaRecorder` (§4.8) |
| R5 | Export raw numbers for analysis | CSV with metadata header (§4.9) |
| R6 | Mark events in the data | Numbered event markers (§4.5) |
| R7 | Detect corrupted or lost data | Protocol 2: checksum + sequence number (§5) |
| R8 | Only real measurements | No simulator in the firmware or the page (removed in 1.1.0) |
| R9 | No installation on the PC; data stays local | Single HTML file in Chrome/Edge; nothing is uploaded |

---

## 2. System overview

![System overview](diagrams/system-overview.svg)

*Editable source: [diagrams/system-overview.drawio](diagrams/system-overview.drawio)*

- The vessel is coupled to the sensor **pneumatically only** (sensor port → tube → vessel). The
  40PC100G is a gauge sensor: it measures relative to the surrounding air and cannot measure
  vacuum.
- The Nano powers the sensor from its +5 V pin and reads it on A0. Wiring:
  [wiring.svg](wiring.svg). The sensor pins are labelled by function only; take the pin numbers
  from the Honeywell 40PC datasheet.
- The Nano and the camera are two independent USB devices. The browser joins them on the PC's
  clock.

---

## 3. Firmware (Arduino Nano)

### 3.1 Platform

| Item | Value |
|---|---|
| Board | Arduino Nano clone, ATmega328P, 5 V, 16 MHz |
| Framework | Arduino, PlatformIO `atmelavr` platform (not version-pinned) |
| PlatformIO board | `nanoatmega328` (old bootloader, §3.6) |
| PC link | Hardware UART → **CH340** USB-to-serial chip → USB; 115200 baud, 8N1 |
| Sensor | Honeywell 40PC100G: analog, 0–100 psi gauge, 0.5–4.5 V at 5.0 V, ratiometric |
| Sensor input | A0 (Nano pin 19) through 1 kΩ, 1 µF from A0 to GND (RC ≈ 1 ms) |
| Sensor supply | +5 V (Nano pin 27), 100 nF at the sensor; GND (pin 29). AREF (pin 18) not connected |
| LED | `LED_BUILTIN` (D13) toggles with each status line (1 s on / 1 s off) |

### 3.2 Build environment

`platformio.ini` defines one environment, `nano_sensor` (also `default_envs`): the data come from
`readPressurePa()` (40PC100G on A0). There is no simulator. The status line always reports
`mode=sensor`; the field is kept only so the line matches protocol 2 of the sister project.

### 3.3 Sensor decoding and transfer function

"40PC100G" = Honeywell 40PC series (amplified, temperature-compensated), 100 psi full scale,
G = gauge. Datasheet transfer function at a 5.0 V supply:

```
Vout = Vs · (0.1 + 0.8 · P / Pmax)          0.5 V at 0 psi, 4.5 V at 100 psi
```

**Why the ADC reference is AVCC.** `sensorBegin()` calls `analogReference(DEFAULT)`, i.e. the
5 V supply. The sensor output is a fixed fraction of the same supply, so the supply cancels:

```
ADC code / 1024 = Vout / Vs = 0.1 + 0.8 · P / Pmax
```

The USB 5 V (often 4.6–5.2 V) therefore does not affect the reading. Switching to the internal
1.1 V reference or driving AREF would break this, and is not allowed.

`readPressurePa(bool &ok)`:

1. Sums `OVERSAMPLE` = 64 back-to-back `analogRead(A0)` conversions (about 112 µs each, ≈ 7 ms
   of the 20 ms period). 64 × 1023 fits easily in the `uint32_t` sum.
2. `ratio = sum / (64 · 1024)`.
3. **Plausibility window:** if `ratio < RATIO_MIN` (0.025) or `ratio > RATIO_MAX` (0.975), sets
   `ok = false`. A reading near either rail means an open or shorted wire, not a pressure. The
   valid sensor output is 0.10–0.90; the margin below 0.10 lets a vented vessel with a small
   negative offset still show "about 0". The window corresponds to about −65 kPa … +754 kPa.
4. Otherwise returns `P = (ratio − 0.1) / 0.8 · (P_MAX_PA − P_MIN_PA) + P_MIN_PA` in Pa, with
   `P_MIN_PA` = 0 and `P_MAX_PA` = 689 475.7 Pa (100 psi).

`sensorBegin()` also discards the first conversion, which can be wrong after power-up or a
reference change.

**Resolution.** The 0–100 psi span covers 0.8 × 1024 ≈ 819 codes, so one ADC step is
689.5 kPa / 819 ≈ **0.84 kPa** (0.12 psi). Averaging 64 conversions, with sensor and ADC noise
as dither, gives roughly **0.1–0.2 kPa** effective resolution and low-pass filters the signal.
Accuracy is set by the sensor's offset and span tolerances (a few kPa), not by the ADC; zeroing
on the page removes the offset.

### 3.4 Sampling loop

`loop()` is a non-blocking, fixed-rate scheduler (no `delay()`):

![Firmware sampling loop](diagrams/firmware-loop.svg)

*Editable source: [diagrams/firmware-loop.drawio](diagrams/firmware-loop.drawio)*

In pseudo-code (`periodUs` = 1 000 000 / `SAMPLE_HZ` = 20 000 µs):

```
every call:
  if micros() < nextUs: return                 (not due yet; wrap-safe signed compare)
  late = (micros() - nextUs) / periodUs
  if late ≥ 2: seq += late; nextUs += late·periodUs   (skip missed slots, no burst)
  nextUs += periodUs                            (deadline-based: no long-term drift)
  thisSeq = seq++
  ms = millis(); pa = readPressurePa(ok)
  if ms - lastStatusMs ≥ 1000: send status line, toggle LED
  if !ok: return                                (slot leaves a gap in seq)
  send "$thisSeq,ms,<pa/1000 as kPa, 2 decimals>*CS"
```

Design decisions:

- **Deadline-based scheduling** (`nextUs += periodUs`) keeps the average rate exactly at
  `SAMPLE_HZ` = 50 Hz regardless of jitter in each loop pass. The `(int32_t)(nowUs - nextUs)`
  compare is safe across the `micros()` wrap (about every 71.6 min).
- **Skip instead of catch up.** Two or more whole periods late, the missed slots are skipped but
  still advance `seq`, so the PC counts them as missing instead of receiving a burst of samples
  taken microseconds apart.
- **Timestamp at acquisition** (`millis()` just before the read). With 64× oversampling the value
  represents the following ≈ 7 ms; that constant offset is negligible next to the camera delay
  the page compensates for. The PC uses the timestamp to rebuild the true sample timing (§4.3).
- **Implausible readings are skipped**, not sent as zeros: a zero would look like a vented vessel.
- The status line is sent from inside the sample slot, also while readings fail, so the page
  still learns the firmware version and mode.

### 3.5 Output framing

All protocol lines go through `sendFramed(prefix, body)`:

1. The complete line `<prefix><body>*<CS>\r\n` is built with `snprintf` in a 112-byte buffer.
   `CS = xorChecksum(body)` as two uppercase hex digits.
2. If formatting fails or the line does not fit, the function returns `false` and nothing is sent.
3. Otherwise it is written with one `Serial.write()` call.

`sendStatus()` builds `" fw=… proto=2 mode=… unit=kPa rate=50 sensor=40PC100G"` and sends it with
prefix `#`. It is sent once from `setup()` (right after `# PressChamber (Nano) ready`) and then
every `STATUS_INTERVAL_MS` (1000 ms) from `loop()`.

**Number formatting.** AVR `snprintf` has no float support (`%f` prints `?`). The value is
therefore converted with `dtostrf(pa / PA_PER_OUT_UNIT, 1, 2, valTxt)` (width 1 = no padding,
2 decimals) and inserted as a string. Calculations are in Pa; only the output is scaled to kPa
(`OUT_UNIT` = `"kPa"`, `PA_PER_OUT_UNIT` = 1000). Two decimals (10 Pa) is finer than the
effective resolution, so nothing is lost.

**No TX-buffer check** (unlike the ESP32 build of the sister project):

- The AVR serial TX buffer is only 64 bytes (63 usable), smaller than the ≈ 83-byte status line.
  An `availableForWrite()` check would never let the status line through.
- It is not needed: the UART shifts bytes out at the baud rate whether or not the PC is reading
  (the CH340 discards or buffers them), so a blocking write always finishes quickly.

Worst-case time per 20 ms period: data line (≈ 25 bytes, ≈ 2 ms at 115200 baud) + status line
once per second (≈ 83 bytes, ≈ 7.5 ms) + oversampling (≈ 7 ms) ≈ 17 ms. If a period is ever
overrun, `loop()` skips the slot and the page sees a gap in `seq`.

### 3.6 USB-serial bridge, bootloader and auto-reset

| Item | Behaviour | Consequence in the design |
|---|---|---|
| CH340 USB-to-serial chip | The baud rate is real (unlike native USB CDC). Windows 10/11 normally installs the driver; otherwise `CH341SER.EXE` from WCH (README) | Firmware and page both use 115200; the page's Baud rate defaults to 115200 |
| Old bootloader (ATmegaBOOT) | Uploads at **57600** baud. Board `nanoatmega328` | Default in `platformio.ini`; this clone has it |
| New bootloader (Optiboot) | Uploads at **115200** baud. Board `nanoatmega328new` | A mismatch makes avrdude fail with "not in sync" / "programmer is not responding": change `board` |
| DTR auto-reset | Opening the port resets the Nano; the bootloader runs for 1–2 s before `setup()` | The page stores nothing until the first status line, which `setup()` sends at start (§4.4) |
| Port ownership | Only one program can hold the COM port | Close the page / Serial Monitor before uploading |

---

## 4. Web application

### 4.1 Structure

A single self-contained HTML file with no external dependencies. It runs in Chrome or Edge on a
desktop, from `file://` or any web server.

| Part | Content |
|---|---|
| `<style>` | Design tokens (CSS custom properties), layout grid, components |
| Markup | Single-row header with status pills; video canvas; readouts; action row (record, Mark event, snapshot, CSV, clear); session chart; settings panel; version dialog; hidden `<video>` |
| `<script>` | One IIFE in strict mode, organised in sections (below) |

| Script section | Responsibility |
|---|---|
| constants & helpers | `UNITS` table, `MIN_SPAN_PA`, `VERSION` / `RELEASED`, `now()` clock, `clamp` |
| state | `S` – all mutable runtime state; `CFG` – snapshot of the settings; `YR/YR2` – auto-range state |
| settings | `loadSettings` / `saveSettings` (localStorage key `pressChamber.v1`), `readCfg` |
| messages | `msg` (status line under the action row, 9 s) |
| data handling | `idxAt`, `avgAtIdx`, `beginStream`, `setSource`, `addSample`, `checkFrame`, `parseLine`, `applyStatus`, `trackSeq`, `handleLine`, `zeroNow`, `addMarker` |
| serial | `toggleSerial`, `readLoop`, `disconnectSerial` |
| camera | `resPreset`, `openStream`, `listCameras`, `camError`, `startCamera`, `stopCamera` |
| drawing helpers | `rr`, `niceTicks`, `fmtSigned`, `fmtTime`, `autoRange`, `visibleExtent`, `plotTrace` |
| video overlay | `drawOverlay`, `drawStagePlaceholder`, `drawComposite`, `drawSession` |
| recording / export | `stamp`, `download`, `startRec`, `stopRec`, `buildCSV`, `saveCSV`, `clearData` |
| UI refresh | `setPill`, `refreshUI` (DOM updates, 5 Hz) |
| main loop / wiring | `frame` (requestAnimationFrame), `init` (event handlers) |

### 4.2 Data path

![Web app data flow](diagrams/webapp-dataflow.svg)

*Editable source: [diagrams/webapp-dataflow.drawio](diagrams/webapp-dataflow.drawio)*

```
Web Serial bytes
  └─ readLoop: TextDecoder (streaming) → split on '\n' → trim
       └─ handleLine
            ├─ ignored during the 0.5 s settle window after connect
            ├─ parseLine → data | status | legacy | comment | bad
            ├─ status  → applyStatus (unit, source, unlocks data)
            ├─ data    → (only after a status line) trackSeq → addSample
            ├─ legacy  → (only if the stream is not protocol 2) addSample
            └─ bad     → S.bad++
addSample(devMs, val)
  ├─ timestamp on the PC clock (§4.3)
  ├─ convert to Pa with the "Sensor sends" unit
  ├─ auto-zero accumulation (only if enabled; first 1 s of a stream)
  ├─ corr = (raw − zeroPa) × scale
  └─ append to S.tPc / S.tDev / S.raw / S.corr; update peak/lowest
```

**Storage:** four parallel arrays with the same index for one sample (`tPc` PC time in s,
`tDev` device ms, `raw` Pa before zero/scale, `corr` corrected Pa). `tPc` is kept strictly
increasing, so `idxAt(t)` can binary-search it in O(log n). At 50 Hz, an hour is 180 000 samples
per array. `readLoop` drops its line buffer if 2000 characters arrive without a newline (wrong
baud rate or garbage).

### 4.3 Time base and clock alignment

- The single time base is `performance.now()/1000` ("PC time"). It is monotonic and never jumps
  when the system clock changes. Samples, markers and recording intervals all use it.
  Wall-clock time is derived only for export (`performance.timeOrigin`).
- **Device → PC clock mapping:** `tPc = deviceTime + devOffset`, where `devOffset` is the
  *smallest* `arrival − deviceTime` seen so far: the line that arrived with the least USB delay
  gives the best estimate. The offset is nudged up by 100 ppm of elapsed time per sample, so it
  can follow crystal drift.
- A device-time jump backwards of more than 0.5 s means the board restarted (for example the
  DTR auto-reset), and the estimate is reset.

### 4.4 Protocol handling and data provenance

- `parseLine` is a **pure function** (no state), which makes it easy to unit-test.
- **Settle window:** lines in the first 0.5 s after opening the port are ignored
  (`S.settleUntil`); they can be partial or stale.
- **Status before data:** in a protocol-2 stream, data lines are dropped until the first valid
  status line. With the Nano's auto-reset this also covers the 1–2 s bootloader time (§3.6).
- **Unit:** `applyStatus` sets "Sensor sends" to the reported unit (`kPa`). An unknown unit blocks
  the data and shows an error.
- **Source tracking:** `S.source` is the current source (`sensor` for protocol 2,
  `unknown (legacy firmware)` otherwise). `S.sources` collects every source that
  contributed to the session. A change of source in a session that already has data adds an
  automatic marker `Source: …`.
- **Composite canvas:** the camera frame is drawn from a hidden `<video>`, with optional
  mirror/flip as a canvas transform. Its size follows the camera resolution (1280 × 960 without a
  camera), but is frozen while recording.
- **Overlay:** reading with peak (top left), session time / label / REC dot (top right), scrolling
  trace (bottom). All sizes are designed for a 720 px high frame, scaled
  by `u = h/720 × Size`.
- **Video delay** (default 150 ms): the overlay shows data at `now − delay`, so pressure lines up
  with the camera's latency. The readout strip below the video shows the latest data.
- **`plotTrace`** is shared by both charts:
  - recording shading, time grid, value grid ("nice" 1-2-5 ticks), markers, trace;
  - with more than 2 samples per pixel it uses **min/max decimation per pixel column**, so spikes
    stay visible;
  - **Y-label skip:** a value label is skipped (the grid line is still drawn) if it is too close
    to the time labels at the bottom, or if `y − 1.1·fs` would be above the top edge. Previously
    such a label was pushed below its line and collided with the next one ("300" on top of
    "250").
- **Units and decimals** (`UNITS`: `f` = Pa per unit, `dec` = display decimals). Decimals are
  chosen for a 0–700 kPa sensor with ≈ 0.1–0.2 kPa resolution:

| Unit | Pa per unit | Decimals | Unit | Pa per unit | Decimals |
|---|---|---|---|---|---|
| kPa | 1000 | 1 | Pa | 1 | 0 |
| bar | 1e5 | 3 | hPa | 100 | 0 |
| mbar | 100 | 0 | mmHg | 133.322 | 0 |
| psi | 6894.757 | 2 | cmH2O | 98.0665 | 0 |

- **Auto Y-range** (`autoRange`): always includes 0 and has a minimum span of
  `MIN_SPAN_PA` = 10 000 Pa (10 kPa), so sensor noise around 0 is not blown up to fill the chart;
  8 % padding. It grows at once and shrinks gradually (factor 0.12 for the overlay, 0.2 for the
  session chart). "Fixed" uses `yMin` / `yMax` in the display unit (defaults −10 and 350).

### 4.7 Camera

`getUserMedia` with soft constraints (the selected resolution, 30 fps, no audio). There is **no
automatic camera pick**: "Default camera" opens the browser's default, and the user chooses any
other camera in the Camera list (a running camera switches at once). On page load, if
`enumerateDevices()` already returns a video input with a label (permission granted on an
earlier visit), `listCameras()` fills the list straight away, so the camera can be chosen before
pressing Start camera. Otherwise the list is filled with real names after the first start.
`devicechange` refreshes the list; unplugging is detected via `track.onended`.

### 4.8 Recording

`canvas.captureStream(30)` → `MediaRecorder`:
- format: the first supported of MP4/H.264 High, MP4/H.264 Baseline, MP4, WebM VP9, VP8, WebM;
- 8 Mbit/s, 1 s chunks.

Chunks are kept in memory and downloaded on stop as `press_chamber_<stamp>.mp4|webm`
(`<stamp>` = local `YYYYMMDD_HHMMSS`). Snapshots are `press_chamber_<stamp>.png`. Recording
intervals are kept in `S.recs` for chart shading and the CSV `recording_time_s` column. The
composite canvas, and so the recording, freezes while the tab is hidden (requestAnimationFrame
is paused); data reception continues.

### 4.9 CSV export

`buildCSV()` writes (file `press_chamber_<stamp>.csv`):

```
# app,Pressure chamber 1.1.0  # exported,…  # session_start,…  # duration_s,…  # samples,…
# mean_rate_Hz,…  # sensor_unit,…  # display_unit,…  # scale_factor,…  # zero_offset_Pa,…
# video_delay_ms,…  # label,…  # markers,…  # recordings,…  # data_source,…
# firmware,…  # sensor,…  # protocol,…  # rejected_lines,…  # missing_samples,…
time_s,device_ms,raw_Pa,pressure_Pa,pressure_<unit>,recording_time_s,marker
…one row per sample…
```

- UTF-8 with BOM and CRLF line endings, for Excel.
- "Swedish" variant: `;` as separator and decimal comma (header included).
- `zero_offset_Pa` and `scale_factor` are the values *at export*; `markers` counts all markers,
  including automatic `Source: …` ones.
- Several markers on one row are joined with ` | `.

### 4.10 Settings and persistence

The settings-panel controls listed in `PERSIST` are stored in `localStorage` (`pressChamber.v1`)
on every change and restored at start. `simOn` and `camSel` are deliberately not persisted.
Samples, markers and video live only in memory: closing the tab loses them, and a "Leave site?"
prompt appears while there is unsaved data or a recording.

---

## 5. Interface specification – serial protocol 2

| Line | Format | Example |
|---|---|---|
| Data | `$<seq>,<ms>,<kPa>*<CS>` | `$3901,39026,19.00*13` |
| Status | `# fw=<v> proto=2 mode=sensor unit=<unit> rate=<Hz> sensor=<name>*<CS>` | `# fw=presschamber-1.1.0 proto=2 mode=sensor unit=kPa rate=50 sensor=40PC100G*<CS>` |
| Comment | `# <text>` (no `fw=`) | `# PressChamber (Nano) ready` |
| Legacy (accepted) | `<ms>,<value>` or `<value>` | `123456,212.37` |

- `seq`: uint32 counter that advances by 1 per sample slot, sent or not. A backwards jump means a
  device restart.
- `ms`: `millis()` at acquisition.
- `kPa`: gauge pressure in the unit named by `unit=` (kPa for this firmware), 2 decimals,
  formatted with `dtostrf`.
- `CS`: XOR of all characters between the first character and `*`, two uppercase hex digits.
- Status repeats every 1 s. `unit` must be a key of the page's `UNITS` table.
- 115200 baud, 8N1. Lines end in `\r\n`; the receiver trims whitespace.
- The format is identical to the sister project's; only `fw=`, `unit=`, `rate=` and `sensor=`
  differ.

---

## 6. Versioning

| Item | Where | Rule |
|---|---|---|
| Firmware | `FW_VERSION` in `main.cpp` (`presschamber-1.1.0`) | Bump on any behaviour change; reported in the status line and the CSV |
| Web app | `VERSION` / `RELEASED` in the script, and the header comment | Bump on functional changes; shown in the footer, the Version dialog and the CSV |
| Protocol | `proto=` in the status line | Bump on any incompatible line-format change |

---

## 7. Verification performed (2026-12-11)

| Test | Result |
|---|---|
| Build the PlatformIO environment `nano_sensor` (1.1.0, simulator removed) | Pass; RAM ≈ 17 %, flash ≈ 23 % |
| Headless Edge end-to-end with a fake Web Serial port and a fake camera (injected via the DevTools protocol), kPa status line | 50 Hz, 0 rejected, 0 missing |
| Same set-up: Mark event, recording (1.0.0) | Numbered markers and recording work |

Not yet verified: **nothing has run on real hardware**. No firmware has been uploaded to a Nano,
the sensor is not wired, and Web Serial through Chrome's port picker with the real CH340 port,
the real 50 Hz rate, checksums and gaps on the real port, and zero/offset with the vessel vented
are untested. The 40PC pin numbering in the wiring is **unverified**; take it from the Honeywell
datasheet.
