/*
  ============================================================================
  PressChamber - Arduino Nano + analog pressure sensor (firmware)
  Board : Arduino Nano (ATmega328P, 5 V, 16 MHz)
  Sensor: Honeywell 40PC100G (0-100 psi gauge, analog, 5 V, ratiometric)
  ============================================================================

  PURPOSE
  -------
  Measures the pressure in a small pressure vessel. The analog, ratiometric
  sensor is read with the Nano's built-in 10-bit ADC and the result is
  streamed over USB serial to the browser page (web/press_chamber_recorder.html),
  which overlays the pressure on a live camera image and records both.

  This is a sister project of SandelinsEarPressure: same board, same pins,
  same sample rate and the same serial format ("protocol 2"), so the code and
  the troubleshooting know-how carry over. Only the sensor and the output
  unit (kPa) differ.

  Wiring: see docs/wiring.svg
      Nano pin 27 (+5V) -> sensor Vs,  100 nF to GND at the sensor
      Nano pin 19 (A0)  <- 1 kOhm <- sensor Vout, 1 uF from A0 to GND
      Nano pin 29 (GND) -> sensor GND
      Nano pin 18 (AREF): not connected
  The sensor's numbered pins are NOT given here on purpose: check them in the
  Honeywell 40PC datasheet before powering up.
  Pneumatics: sensor pressure port -> tube -> pressure vessel. "G" = gauge:
  the sensor measures relative to the surrounding air (vented reference).

  SENSOR DECODING (40PC 100 G)
  ----------------------------
    40PC  Honeywell 40PC series, amplified and temperature-compensated
    100   full scale 100 psi (= 689.5 kPa = 6.895 bar)
    G     gauge pressure (relative to atmosphere)
  Transfer function (datasheet, 5.0 V supply, ratiometric):
      Vout = Vs * (0.1 + 0.8 * P / Pmax)
  i.e. 0.5 V at 0 psi and 4.5 V at 100 psi with a 5.0 V supply.
  The sensor cannot measure vacuum: below 0 psi gauge the output stays near
  0.5 V (and readings slightly below 0 are just offset error).

  WHY THE ADC REFERENCE IS LEFT AT "DEFAULT" (AVCC = the 5 V supply)
  ----------------------------------------------------------------
  The sensor output is a fixed fraction of its own supply, and the ADC with
  the default reference measures its input as a fraction of the same 5 V.
  The supply therefore cancels out:
      ADC code / 1024 = Vout / Vs = 0.1 + 0.8 * P / Pmax
  so the loosely regulated USB 5 V (often 4.6-5.2 V) does not affect the
  reading. Do NOT switch to the internal 1.1 V reference, and do not connect
  anything to AREF.

  RESOLUTION AND RATE
  -------------------
  The 0-100 psi span covers 0.8 * 1024 = ~819 ADC codes, so one ADC step is
  689.5 kPa / 819 = ~0.84 kPa (0.12 psi). Each output sample is the average
  of OVERSAMPLE (64) conversions taken back to back (~7 ms of the 20 ms
  period at 50 Hz). With the sensor and ADC noise acting as dither this gives
  roughly 0.1-0.2 kPa effective resolution and also low-pass filters the
  signal. Accuracy is limited by the sensor's offset and span tolerances (a
  few kPa), not by the ADC; the page's zeroing removes the offset.

  WIRE FORMAT: protocol 2 (identical to SandelinsEarPressure)
  ----------------------------------------------------------
      $<seq>,<ms>,<pressure in kPa, 2 decimals>*<CS>
      # fw=presschamber-1.0.0 proto=2 mode=<sensor|simulate> unit=kPa rate=50 sensor=40PC100G*<CS>
  CS  = XOR of all characters between the first character and '*', two hex
        digits.
  seq = sample number; it advances for every sample slot, so the page counts
        any slot without a line (out-of-range reading, skipped slot) as a
        missing sample.
  The status line is repeated every second; the page reads the unit from it
  (unit=kPa) and shows red SIMULATED warnings when mode=simulate.
  Two decimals = 0.01 kPa (10 Pa) steps, finer than the effective resolution,
  so nothing is lost by the rounding. Calculations inside this firmware are
  in Pa; only the output is scaled to kPa.

  NANO SPECIFICS
  --------------
  * The Nano talks to the PC through a USB-to-serial chip (usually a CH340
    on clones; see README for the driver), so the BAUD RATE MATTERS: 115200,
    which is also the page's default.
  * Opening the port resets the Nano (DTR auto-reset) and the bootloader
    runs for 1-2 s before this program starts. The page handles that: it
    waits for the first status line before storing data.
  * AVR's snprintf() has no float support (%f prints '?'), so the pressure
    is formatted with dtostrf().

  BUILD ENVIRONMENTS (platformio.ini)
  -----------------------------------
    nano_sensor   : reads the sensor on A0
    nano_simulate : synthetic fill / hold / vent cycle, reported as
                    mode=simulate (the page shows red warnings)
  ============================================================================
*/

#include <Arduino.h>
#include <stdlib.h>    // dtostrf()

// ---------------------------------------------------------------------------
// Compile-time configuration
// ---------------------------------------------------------------------------

// Simulator or real sensor. Set by platformio.ini (-DSIMULATE=0/1); defaults
// to the simulator so an unconfigured build can never pose as real data.
#ifndef SIMULATE
#define SIMULATE 1
#endif

// Output sample rate in Hz. 50 Hz is plenty for filling and venting a small
// vessel. The period (20 ms) must stay longer than OVERSAMPLE ADC
// conversions (~0.11 ms each).
#define SAMPLE_HZ 50

// Number of ADC conversions averaged into one output sample. 64 x 1023 fits
// easily in the 32-bit sum. 64 conversions take ~7 ms at the default ADC
// clock (125 kHz, ~112 us per analogRead incl. overhead).
#define OVERSAMPLE 64

// Analog input the sensor output is wired to (Nano physical pin 19).
#define SENSOR_PIN A0

// Sensor full-scale range in Pa: 0 to 100 psi gauge (1 psi = 6894.757 Pa).
#define P_MIN_PA (0.0f)
#define P_MAX_PA (689475.7f)

// Plausibility window for the sensor output, as a fraction of the supply.
// The valid output is 0.10-0.90 of Vs. A reading near either rail means a
// wiring fault (open or shorted wire), not a pressure, and is not sent.
// The lower limit leaves room for slightly negative readings (offset error,
// or a little vacuum) so a vented vessel still shows "about 0".
#define RATIO_MIN 0.025f
#define RATIO_MAX 0.975f

// Version, sensor name and status interval, reported in the status line and
// written by the page into every CSV file.
#define FW_VERSION "presschamber-1.0.0"

// Output unit. OUT_UNIT is the unit name sent in the status line; it must be
// a unit the page knows (Pa, hPa, kPa, mbar, bar, psi, mmHg, cmH2O).
// PA_PER_OUT_UNIT converts: value sent = pressure in Pa / PA_PER_OUT_UNIT.
#define OUT_UNIT "kPa"
#define PA_PER_OUT_UNIT 1000.0f
#define SENSOR_NAME "40PC100G"
#define STATUS_INTERVAL_MS 1000

// Mode text for the status line, derived from the same SIMULATE switch that
// selects the data source, so a simulator build cannot claim mode=sensor.
#if SIMULATE
#define MODE_NAME "simulate"
#else
#define MODE_NAME "sensor"
#endif

/* ------------------------------------------------------------------ */
/* Sensor                                                               */
/* ------------------------------------------------------------------ */

// One-time set-up of the analog input.
void sensorBegin() {
  // AVCC (= 5 V) as ADC reference: ratiometric with the sensor (see header).
  analogReference(DEFAULT);
  pinMode(SENSOR_PIN, INPUT);
  // The first conversion after power-up / a reference change can be off;
  // read once and discard it.
  (void)analogRead(SENSOR_PIN);
}

// Read one pressure sample.
//   ok (out) : false if the averaged reading lies outside the plausibility
//              window (wiring fault); true otherwise.
//   return   : gauge pressure in Pa (relative to the surrounding air).
float readPressurePa(bool &ok) {
  // Sum OVERSAMPLE back-to-back conversions. Blocking is fine here: it takes
  // ~7 ms of the 20 ms sample period and nothing else needs the CPU.
  uint32_t sum = 0;
  for (uint8_t i = 0; i < OVERSAMPLE; i++) sum += analogRead(SENSOR_PIN);

  // Average as a fraction of the supply. The ATmega ADC maps 0..Vref to
  // codes 0..1023 with code = Vin * 1024 / Vref, hence the division by 1024.
  float ratio = (float)sum / (OVERSAMPLE * 1024.0f);

  if (ratio < RATIO_MIN || ratio > RATIO_MAX) { ok = false; return 0; }
  ok = true;
  // Invert the transfer function:
  //   P = (ratio - 0.1) / 0.8 * (Pmax - Pmin) + Pmin
  // which for this 0-100 psi part is (ratio - 0.1) * 861844.6 Pa.
  return (ratio - 0.1f) / 0.8f * (P_MAX_PA - P_MIN_PA) + P_MIN_PA;
}

/* ------------------------------------------------------------------ */
/* Simulated fill / hold / vent cycle                                   */
/* ------------------------------------------------------------------ */

// Smooth S-curve from 0 to 1 for x in [0,1] (clamped outside).
static float smoothstep01(float x) {
  if (x < 0) x = 0;
  if (x > 1) x = 1;
  return x * x * (3 - 2 * x);
}

// Simulated gauge pressure in Pa at time t (s). 30-s cycle:
//   0-2 s    vented (0 kPa)
//   2-5 s    filling: S-shaped ramp up to 300 kPa
//   5-15 s   holding, with a slow leak (-0.8 kPa/s)
//   15 s on  venting: exponential decay (time constant 1.5 s)
// plus +/-0.3 kPa of noise throughout.
float simulatedPa(float t) {
  float p = fmod(t, 30.0f), v = 0;
  if (p >= 2.0f && p < 5.0f) {
    v = 300000.0f * smoothstep01((p - 2.0f) / 3.0f);       // fill
  } else if (p >= 5.0f && p < 15.0f) {
    v = 300000.0f - 800.0f * (p - 5.0f);                   // hold with slow leak
  } else if (p >= 15.0f) {
    v = 292000.0f * exp(-(p - 15.0f) / 1.5f);              // vent (starts where the hold ended)
  }
  return v + (float)random(-300, 301);
}

/* ------------------------------------------------------------------ */
/* Line framing (protocol 2)                                            */
/* ------------------------------------------------------------------ */

// XOR of all characters of a zero-terminated string (NMEA-style checksum).
static uint8_t xorChecksum(const char *s) {
  uint8_t c = 0;
  while (*s) c ^= (uint8_t)*s++;
  return c;
}

// Send <prefix><body>*<CS>\r\n as one write.
//
// There is NO "does it fit in the buffer" check:
//  * the AVR serial TX buffer is only 64 bytes (63 usable), smaller than the
//    ~85-byte status line, so such a check would never let it through;
//  * it is not needed: the UART shifts bytes out at the baud rate whether or
//    not the PC is reading, so a blocking write always finishes quickly.
// Worst case per 20 ms period: data line (~25 bytes, ~2 ms at 115200 baud)
// + status line once per second (~85 bytes, ~7.5 ms) + oversampling (~7 ms)
// = ~17 ms, still inside the period. If a period is ever overrun, loop()
// skips the missed slot and the page sees it as a gap in seq.
// Returns false only if the line could not be formatted.
static bool sendFramed(char prefix, const char *body) {
  char line[112];
  int n = snprintf(line, sizeof line, "%c%s*%02X\r\n", prefix, body, xorChecksum(body));
  if (n <= 0 || n >= (int)sizeof line) return false;     // formatting error / too long
  Serial.write((const uint8_t *)line, n);
  return true;
}

// Status line; the body starts with a space so it reads "# fw=...".
static void sendStatus() {
  char body[104];
  snprintf(body, sizeof body, " fw=%s proto=2 mode=%s unit=%s rate=%d sensor=%s",
           FW_VERSION, MODE_NAME, OUT_UNIT, SAMPLE_HZ, SENSOR_NAME);
  sendFramed('#', body);
}

/* ------------------------------------------------------------------ */
/* Arduino entry points                                                 */
/* ------------------------------------------------------------------ */

void setup() {
  // 115200 baud must match the page's "Baud rate" setting (its default).
  Serial.begin(115200);
  sensorBegin();
  // On-board LED (D13, Nano pin 16) blinks once per status line as a
  // simple "firmware is running" indicator.
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.println("# PressChamber (Nano) ready");
  sendStatus();
}

// Fixed-rate sampler without delay():
//  * deadline-based, so there is no long-term drift;
//  * missed slots are skipped rather than caught up in a burst;
//  * every slot gets a sequence number, so gaps are visible on the PC.
void loop() {
  static uint32_t nextUs = micros();
  const uint32_t periodUs = 1000000UL / SAMPLE_HZ;  // 20 000 us at 50 Hz
  static uint32_t seq = 0;

  uint32_t nowUs = micros();
  // Wrap-safe "not due yet" test (micros() wraps every ~71.6 min).
  if ((int32_t)(nowUs - nextUs) < 0) return;

  // Two or more whole periods late: skip those slots (they count as missing).
  uint32_t late = (nowUs - nextUs) / periodUs;
  if (late >= 2) {
    seq += late;
    nextUs += late * periodUs;
  }
  nextUs += periodUs;
  uint32_t thisSeq = seq++;

  // Time stamp at acquisition. With 64x oversampling the reading represents
  // the ~7 ms after this instant; that small constant offset is irrelevant
  // next to the camera delay the page compensates for.
  uint32_t ms = millis();
  bool ok = true;
#if SIMULATE
  float pa = simulatedPa(ms / 1000.0f);
#else
  float pa = readPressurePa(ok);
#endif

  // Status line once per second (also when readings are failing, so the page
  // still learns the firmware version and mode). Toggle the LED with it.
  static uint32_t lastStatusMs = 0;
  if (ms - lastStatusMs >= STATUS_INTERVAL_MS) {
    lastStatusMs = ms;
    sendStatus();
    digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
  }

  if (!ok) return;  // implausible reading: leave a gap in seq instead of sending it

  // Scale Pa to the output unit (kPa), then format with dtostrf (AVR
  // snprintf cannot print floats). Width 1 = no padding; 2 decimals.
  char valTxt[16];
  dtostrf(pa / PA_PER_OUT_UNIT, 1, 2, valTxt);
  char body[48];
  snprintf(body, sizeof body, "%lu,%lu,%s",
           (unsigned long)thisSeq, (unsigned long)ms, valTxt);
  sendFramed('$', body);
}
