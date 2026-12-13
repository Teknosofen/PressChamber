// =============================================================================
// PressChamber version 2 - recorder firmware for the LilyGo T-Display S3
// =============================================================================
//
// FW id: presschamber-2.0.0, serial protocol 3 (read by
// web/press_chamber_recorder.html v2.0.0). Design: docs/DESIGN_ver2.docx;
// wiring: docs/diagrams/wiring-v2.svg; pins: PinConfig.h.
//
// What it does
// ------------
// A 20 Hz slot clock (one slot = 50 ms, sequence number seq = slot number;
// 20 Hz is enough for the vessel pressure, user's decision 2026-12-13).
// In every slot:
//   * pressure: one 2-byte read of the Honeywell ABP (I2C bus 1, 0x28), gauge
//     pressure in kPa;
//   * O2 cell: the latest result of the ADS1115 (I2C bus 0, 0x48), which runs
//     on its own at 64 SPS, AIN0-AIN1, +-0.256 V, in mV;
//   * one data line  $<seq>,<ms>,<kPa>,<mV>*CS. A field is EMPTY when its
//     sensor gave no value in this slot (missing, or a failed read), e.g.
//     "$120,2404,,11.482*CS" = O2 cell only, no pressure sensor. The line is
//     sent when at least one of the two has a value; with neither, the slot
//     leaves a gap in seq (counted by the page as a missing sample).
// Besides the slots, from the main loop:
//   * Port 1 (Serial1, Hummingbird): every complete text line is forwarded
//     as  @1,<seq>,<text>*CS  (decoded in the page by a "sensor profile");
//   * Port 2 (Serial2, PyroScience FDO2): a non-blocking #MRAW measurement
//     every FDO2_PERIOD_MS (or as soon as the previous answer is in, if the
//     sensor is slower than that); each result goes out as
//     @2,<seq>,<pO2 hPa>,<temp C>,<status hex>,<p mbar>,<RH %>*CS ;
//   * once per second a status line
//     # fw=presschamber-2.0.0 proto=3 mode=sensor unit=kPa rate=20 sensor=ABP150PG
//       p=<st> o2cell=<st> s1=raw,19200,<st> s2=fdo2,<st>*CS
//     where each <st> is none (never seen), ok, or lost (no good data for 2 s);
//   * the display shows all values (4 Hz).
// <seq> on an @ line is the seq of the newest slot, so the page can put the
// O2 value at the time of the pressure sample it belongs to.
//
// CS = XOR of all characters between the first character ('$', '@', '#')
// and '*', as two upper-case hex digits (same rule as protocol 2).
//
// Missing hardware is normal during bring-up: every device is optional, is
// looked for again once per second, and is reported in the status line.
// There is NO simulated data (project rule): a missing device sends nothing.
// =============================================================================

#include <Arduino.h>
#include <Wire.h>
#include <TFT_eSPI.h>
#include "PinConfig.h"
#include "FDO2_Sensor.h"

// ---- Identification and timing ----------------------------------------------
static const char    *FW_ID          = "presschamber-2.0.0";
static const uint32_t SLOT_MS        = 50;     // 20 Hz pressure / cell rate (rate= in the status line follows it)
static const uint32_t STATUS_MS      = 1000;   // status line period
static const uint32_t PROBE_MS       = 1000;   // look again for missing I2C devices
static const uint32_t LOST_MS        = 2000;   // no good data this long -> "lost"
// FDO2 rate: 5 Hz. Measured on the real sensor (2026-12-12): one #MRAW round
// trip takes 164-169 ms (about 120 ms of it is the sensor's own measurement,
// about 42 ms the reply at 19200 baud), so ~6 Hz is its maximum; 200 ms gives
// a steady 5 Hz with some margin.
static const uint32_t FDO2_PERIOD_MS = 200;    // one #MRAW measurement every 200 ms (5 Hz)
static const uint32_t FDO2_TIMEOUT_MS = 1000;  // give up on an answer after 1 s
static const uint32_t DISPLAY_MS     = 250;    // display refresh

// I2C bus 0 (ADS1115) runs at 100 kHz instead of the 400 kHz in PinConfig.h:
// the Adafruit board's 10 kOhm pull-ups give slow edges, and at 400 kHz the
// bus timed out about every 2 s (core error 263 = timeout, 2026-12-13). The
// cell needs only two short transfers per 50 ms slot, so 100 kHz is ample.
static const uint32_t I2C0_CLOCK_HZ  = 400000;

// ---- ADS1115 (TI SBAS444E) ----------------------------------------------------
static const uint8_t  ADS_REG_CONVERSION = 0x00;   // latest result, 16-bit two's complement
static const uint8_t  ADS_REG_CONFIG     = 0x01;   // configuration register
// 0x0A63 = MUX 000 (AIN0-AIN1), PGA 101 (+-0.256 V), MODE 0 (continuous),
//          DR 011 (64 SPS), comparator off (COMP_QUE 11).
static const uint16_t ADS_CONFIG_O2      = 0x0A63;
static const float    ADS_MV_PER_LSB     = 0.0078125f; // 256 mV / 32768

// ---- Honeywell ABPMANV150PG2A3 (same conversion as AllFlusher) ----------------
// 14-bit output, 10-90 % transfer function: 1638 counts = 0 psi,
// 1638 + 13107 counts = 150 psi (gauge).
static const float ABP_COUNTS_MIN  = 1638.0f;
static const float ABP_COUNTS_SPAN = 13107.2f;
static const float ABP_RANGE_PSI   = 150.0f;
static const float KPA_PER_PSI     = 6.89476f;

// ---- Device state, as reported in the status line -------------------------------
// seen   : the device has given good data at least once since start-up
// lastOk : millis() of the last good data
// The state text is "none" (never seen), "ok" (good data within LOST_MS) or
// "lost" (seen before, nothing good for LOST_MS).
struct DevState {
  bool     seen   = false;
  uint32_t lastOk = 0;
  void good(uint32_t now) { seen = true; lastOk = now; }
  bool isOk(uint32_t now) const { return seen && now - lastOk < LOST_MS; }
  const char *text(uint32_t now) const { return !seen ? "none" : isOk(now) ? "ok" : "lost"; }
};
static DevState stP, stCell, stS1, stS2;

// ---- Hardware objects -----------------------------------------------------------
static TFT_eSPI    tft;               // display (landscape 320 x 170)
static FDO2_Sensor fdo2(Serial2);     // FDO2 driver (src/esp32/FDO2_Sensor.*)

// ---- Runtime state ---------------------------------------------------------------
static uint32_t seq          = 0;     // number of the NEXT slot (= seq of its $ line)
static uint32_t slotSeq      = 0;     // number of the newest slot done (used on @ lines)
static uint32_t nextSlotMs   = 0;     // deadline of the next slot
static uint32_t lastStatusMs = 0;
static uint32_t lastProbeMs  = 0;
static uint32_t lastFdo2Ms   = 0;     // when the last #MRAW was started
static uint32_t lastDispMs   = 0;
static bool     adsReady     = false; // ADS1115 configured (re-checked every PROBE_MS)
static uint32_t adsErrors    = 0;     // failed ADS1115 reads in the current status period
static uint32_t adsFailRun   = 0;     // consecutive slots without a cell reading

// After this many consecutive slots without a cell reading (0.5 s) the
// ADS1115 counts as gone and is configured again at the next probe. A
// single failed read only costs its own slot (empty mV field).
static const uint32_t ADS_FAIL_LIMIT = 500 / SLOT_MS;   // 0.5 s worth of slots

static bool     abpPresent   = false; // ABP answered its address at the last probe
static bool     fdo2Busy     = false; // an #MRAW answer is pending

// Newest values, for the display.
static float    lastKPa = NAN, lastMV = NAN;
static String   s1Line;               // Hummingbird line being assembled
static String   s1Last = "-";         // last complete Hummingbird line
static FDO2_Sensor::MeasurementData lastFdo2 = {};
static String   fdo2Note = "-";       // last FDO2 error text (or "-")

// FDO2 timing statistics, collected over one status period (1 s) and then
// reported in a "# fdo2 ..." comment line and on the display:
//   fdo2Count   : good results in this period (= achieved rate in Hz)
//   fdo2RttSum  : sum of the round-trip times (command sent -> answer complete), ms
//   fdo2RttMax  : longest round trip in this period, ms
static uint32_t fdo2Count = 0, fdo2RttSum = 0, fdo2RttMax = 0;
static uint32_t fdo2Rate  = 0;        // fdo2Count of the last full period, for the display

// =================================================================================
// Output: framed lines on the USB serial port
// =================================================================================

// Send one line with its checksum. 'body' is the whole line WITHOUT "*CS",
// starting with its marker character ('$', '@' or '#'); the checksum covers
// everything after that first character.
static void sendFramed(const String &body) {
  uint8_t cs = 0;
  for (size_t i = 1; i < body.length(); i++) cs ^= (uint8_t)body[i];
  char tail[6];
  snprintf(tail, sizeof tail, "*%02X\n", cs);
  Serial.print(body);
  Serial.print(tail);
}

// =================================================================================
// I2C helpers
// =================================================================================

// True if a device ACKs its address (empty write = the usual I2C "ping").
// Used before reading, because a read from an absent device makes the core
// print an "[E] Wire.cpp ... i2cRead returned Error" line on the USB port,
// which would land in the middle of the data stream.
static bool i2cPresent(TwoWire &bus, uint8_t addr) {
  bus.beginTransmission(addr);
  return bus.endTransmission() == 0;
}

// 16-bit register write / read on the ADS1115 (MSB first).
static bool adsWriteReg(uint8_t reg, uint16_t value) {
  Wire.beginTransmission(ADS1115_ADDR);
  Wire.write(reg);
  Wire.write((uint8_t)(value >> 8));
  Wire.write((uint8_t)(value & 0xFF));
  return Wire.endTransmission() == 0;
}
// I2C diagnostics of bus 0 for the "# stats" line (reset every period):
//   i2cWrErr  : failed pointer writes; i2cWrCode = the last endTransmission()
//               code (2 = address NACK, 3 = data NACK, 4 = other, 5 = timeout)
//   i2cRdErr  : reads that returned fewer than 2 bytes
//   i2cMaxUs  : longest adsReadReg() call in microseconds
static uint32_t i2cWrErr = 0, i2cRdErr = 0, i2cMaxUs = 0;
static uint8_t  i2cWrCode = 0;

static bool adsReadReg(uint8_t reg, uint16_t &value) {
  uint32_t t0 = micros();
  bool ok = false;
  Wire.beginTransmission(ADS1115_ADDR);
  Wire.write(reg);
  uint8_t e = Wire.endTransmission();
  if (e != 0) { i2cWrErr++; i2cWrCode = e; }                  // no ACK / bus error
  else if (Wire.requestFrom((uint8_t)ADS1115_ADDR, (uint8_t)2) != 2) i2cRdErr++;
  else { value = ((uint16_t)Wire.read() << 8) | Wire.read(); ok = true; }
  uint32_t us = micros() - t0;
  if (us > i2cMaxUs) i2cMaxUs = us;
  return ok;
}

// Write the O2-cell configuration and read it back (bit 15, OS, reads
// differently from what is written, so it is masked out).
static bool adsSetup() {
  if (!i2cPresent(Wire, ADS1115_ADDR)) return false;
  uint16_t readBack = 0;
  if (!adsWriteReg(ADS_REG_CONFIG, ADS_CONFIG_O2)) return false;
  if (!adsReadReg(ADS_REG_CONFIG, readBack)) return false;
  return (readBack & 0x7FFF) == (ADS_CONFIG_O2 & 0x7FFF);
}

// One 2-byte read of the ABP. Status bits (top two): 0 = valid, 1 = command
// mode, 2 = stale (no new conversion since the last read: the value is still
// right, only not new), 3 = diagnostic fault. Valid and stale are accepted.
static bool readAbp(float &kPa) {
  if (Wire1.requestFrom((uint8_t)ABP_ADDR, (uint8_t)2) != 2) return false;
  uint8_t msb = Wire1.read();
  uint8_t lsb = Wire1.read();
  uint8_t status = msb >> 6;
  if (status == 1 || status == 3) return false;
  uint16_t counts = ((uint16_t)(msb & 0x3F) << 8) | lsb;
  kPa = (counts - ABP_COUNTS_MIN) * ABP_RANGE_PSI / ABP_COUNTS_SPAN * KPA_PER_PSI;
  return true;
}

// Once per second: look for I2C devices that are missing, and configure the
// ADS1115 again if it has come back (e.g. after a loose wire), because it
// forgets its configuration when it loses power.
static void probeI2c() {
  abpPresent = i2cPresent(Wire1, ABP_ADDR);
  if (!adsReady) {
    adsReady = adsSetup();
  } else {
    // Still configured? After a power glitch the ADS1115 restarts with its
    // default configuration (single-shot, +-2.048 V), which would give wrong
    // mV values without any read error. Compare and configure again if needed.
    uint16_t cfg;
    if (adsReadReg(ADS_REG_CONFIG, cfg) && (cfg & 0x7FFF) != (ADS_CONFIG_O2 & 0x7FFF)) adsReady = adsSetup();
  }
}

// =================================================================================
// One 20 Hz slot: pressure + cell -> $ line
// =================================================================================
static void doSlot(uint32_t now) {
  // O2 cell (optional). A failed read only costs this slot's cell value
  // (empty mV field). It is NOT retried at once: on the real board a retry
  // right after a failure failed as well and only added another timeout.
  // After ADS_FAIL_LIMIT such slots in a row the ADS1115 is configured
  // again at the next probe. Failed reads are counted and reported in the
  // "# stats" comment line.
  float mV = NAN;
  if (adsReady) {
    uint16_t raw;
    bool ok = adsReadReg(ADS_REG_CONVERSION, raw);
    if (ok) {
      mV = (int16_t)raw * ADS_MV_PER_LSB;
      stCell.good(now);
      adsFailRun = 0;
    } else {
      adsErrors++;
      if (++adsFailRun >= ADS_FAIL_LIMIT) { adsReady = false; adsFailRun = 0; }
    }
  }
  lastMV = mV;

  // Pressure (optional, like the cell). A failed read waits for the next probe.
  float kPa = NAN;
  if (abpPresent) {
    if (readAbp(kPa)) stP.good(now);
    else { kPa = NAN; if (!i2cPresent(Wire1, ABP_ADDR)) abpPresent = false; }
  }
  lastKPa = kPa;

  // $<seq>,<ms>,<kPa>,<mV> with an empty field for a sensor without a value;
  // no line at all if neither sensor has one.
  if (!isnan(kPa) || !isnan(mV)) {
    String line = "$" + String(seq) + "," + String(now) + ",";
    if (!isnan(kPa)) line += String(kPa, 2);
    line += ",";
    if (!isnan(mV)) line += String(mV, 3);
    sendFramed(line);
  }
}

// =================================================================================
// Port 1: Hummingbird text lines -> @1 lines
// =================================================================================
static void pumpHummingbird(uint32_t now) {
  while (Serial1.available()) {
    char c = (char)Serial1.read();
    stS1.good(now);                                   // any byte = the port is alive
    if (c == '\r' || c == '\n') {
      if (s1Line.length()) {
        s1Last = s1Line;
        sendFramed("@1," + String(slotSeq) + "," + s1Line);
        s1Line = "";
      }
    } else if (s1Line.length() < 80) {
      // Printable characters only; '*' would look like the start of our
      // checksum to a human reader, so it is replaced as well.
      s1Line += (c >= 32 && c < 127 && c != '*') ? c : '.';
    }
  }
}

// =================================================================================
// Port 2: FDO2 measurements -> @2 lines (non-blocking)
// =================================================================================
static void serviceFdo2(uint32_t now) {
  // Start a new #MRAW measurement every FDO2_PERIOD_MS.
  if (!fdo2Busy && now - lastFdo2Ms >= FDO2_PERIOD_MS) {
    lastFdo2Ms = now;
    fdo2Busy = fdo2.startMeasurementAsync(true);
  }
  if (!fdo2Busy) return;

  if (fdo2.isResponseReady()) {
    fdo2Busy = false;
    FDO2_Sensor::MeasurementData d = {};
    if (fdo2.getAsyncResult(d)) {
      stS2.good(now);
      uint32_t rtt = now - lastFdo2Ms;                  // lastFdo2Ms = when #MRAW was sent
      fdo2Count++; fdo2RttSum += rtt; if (rtt > fdo2RttMax) fdo2RttMax = rtt;
      lastFdo2 = d;
      fdo2Note = "-";
      char st[12];
      snprintf(st, sizeof st, "%lX", (unsigned long)d.status);
      sendFramed("@2," + String(slotSeq) + "," +
                 String(d.oxygenPartialPressure_hPa, 2) + "," +
                 String(d.temperature_C, 2) + "," + st + "," +
                 String(d.ambientPressure_mbar, 1) + "," +
                 String(d.relativeHumidity_percent, 1));
    } else {
      // Answer arrived but was an #ERRO or could not be parsed: note it on
      // the display and as a comment line (the page ignores '#' lines that
      // are not status lines).
      fdo2Note = fdo2.getLastErrorString();
      Serial.print("# fdo2 error: ");
      Serial.println(fdo2Note);
    }
  } else if (now - lastFdo2Ms > FDO2_TIMEOUT_MS + 50) {
    // No complete answer in time. The driver's own timeout (same length,
    // counted from the same moment) has cleared its pending flag by now, so
    // a new measurement can be started at the next period.
    fdo2Busy = false;
    if (stS2.seen) fdo2Note = "no answer";
  }
}

// =================================================================================
// Status line and display
// =================================================================================
static void sendStatus(uint32_t now) {
  String s = String("# fw=") + FW_ID + " proto=3 mode=sensor unit=kPa rate=" + String(1000 / SLOT_MS) + " sensor=ABP150PG" +
             " p=" + stP.text(now) + " o2cell=" + stCell.text(now) +
             " s1=raw," + HUMMINGBIRD_BAUD + "," + stS1.text(now) +
             " s2=fdo2," + stS2.text(now);
  sendFramed(s);

  // Statistics of the last period, as a comment line (the page ignores '#'
  // lines that are not status lines): FDO2 rate and round-trip time (only
  // while the FDO2 answers) and the number of failed ADS1115 reads.
  if (fdo2Count) {
    Serial.printf("# stats fdo2_rate=%lu/s rtt_avg=%lu ms rtt_max=%lu ms ads_err=%lu\n", (unsigned long)fdo2Count,
                  (unsigned long)(fdo2RttSum / fdo2Count), (unsigned long)fdo2RttMax, (unsigned long)adsErrors);
  } else {
    Serial.printf("# stats ads_err=%lu\n", (unsigned long)adsErrors);
  }
  Serial.printf("# i2c0 wr_err=%lu (last code %u) rd_err=%lu max_read=%lu us\n",
                (unsigned long)i2cWrErr, i2cWrCode, (unsigned long)i2cRdErr, (unsigned long)i2cMaxUs);
  i2cWrErr = i2cRdErr = i2cMaxUs = 0; i2cWrCode = 0;
  fdo2Rate = fdo2Count;
  fdo2Count = fdo2RttSum = fdo2RttMax = 0;
  adsErrors = 0;
}

// One text row (font 2, 16 px; 18 px per row), padded so old text is erased.
static void showRow(int row, uint16_t colour, const String &text) {
  tft.setTextColor(colour, TFT_BLACK);
  tft.setTextPadding(tft.width());
  tft.drawString(text, 4, 4 + row * 18, 2);
}

// Colours: the SAME as in the web page (CH in web/press_chamber_recorder.html):
// vessel pressure white, O2 cell green, FDO2 orange-yellow (TFT_ORANGE =
// #FFB400), Hummingbird yellow. Change both places together.
static void updateDisplay(uint32_t now) {
  showRow(1, TFT_WHITE,  "Pressure: " + (isnan(lastKPa) ? String(stP.text(now)) : String(lastKPa, 2) + " kPa"));
  showRow(2, TFT_GREEN,  "O2 cell:  " + (isnan(lastMV)  ? String(stCell.text(now)) : String(lastMV, 3) + " mV"));
  if (stS2.isOk(now)) {
    showRow(3, TFT_ORANGE, "FDO2: " + String(lastFdo2.oxygenPartialPressure_hPa, 1) + " hPa pO2  " +
                           String(fdo2.convertToPercentO2(lastFdo2.oxygenPartialPressure_hPa,
                                                          lastFdo2.ambientPressure_mbar), 2) + " %");
    showRow(4, TFT_ORANGE, "  " + String(lastFdo2.temperature_C, 1) + " C  " +
                           String(lastFdo2.ambientPressure_mbar, 1) + " mbar  " +
                           String(lastFdo2.relativeHumidity_percent, 1) + " %RH  " +
                           // FDO2 status ("OK" or the warning/error text) on the same
                           // row as the readings, to save a display line.
                           fdo2.getStatusString(lastFdo2.status));
  } else {
    showRow(3, TFT_ORANGE, String("FDO2: ") + stS2.text(now));
    showRow(4, TFT_ORANGE, "  " + fdo2Note);
  }
  showRow(5, TFT_YELLOW, String("Hummingbird: ") + stS1.text(now));
  showRow(6, TFT_YELLOW, "  " + s1Last);
  showRow(7, TFT_DARKGREY, "seq " + String(slotSeq) + "   FDO2 " + String(fdo2Rate) + "/s");
}

// =================================================================================
void setup() {
  // USB CDC serial (native USB). Short wait so the first lines are not lost
  // while the PC enumerates the port.
  Serial.begin();
  delay(1500);

  // Display: power on (GPIO15), backlight pin as output, then the library
  // (same order as AllFlusher).
  pinMode(DISPLAY_POWER_PIN, OUTPUT);
  digitalWrite(DISPLAY_POWER_PIN, HIGH);
  pinMode(TFT_BL, OUTPUT);
  tft.init();
  tft.setRotation(1);
  tft.fillScreen(TFT_BLACK);
  showRow(0, TFT_CYAN, String("PressChamber ") + FW_ID);
  showRow(1, TFT_WHITE, "starting...");

  // I2C bus 0 (ADS1115) at 100 kHz, bus 1 (ABP) at 400 kHz, then look for both.
  Wire.begin(I2C0_SDA_PIN, I2C0_SCL_PIN, I2C0_CLOCK_HZ);    // ADS1115: 100 kHz, see I2C0_CLOCK_HZ
  Wire1.begin(I2C1_SDA_PIN, I2C1_SCL_PIN, I2C_CLOCK_HZ);
  // NOTE: the Wire timeout is left at its default (50 ms). Shorter values
  // (5 and 20 ms) were tried on 2026-12-13 and made most ADS1115 reads FAIL.
  probeI2c();

  // Port 1: Hummingbird, 19200 8N1.
  Serial1.begin(HUMMINGBIRD_BAUD, SERIAL_8N1, SERIAL1_RX_PIN, SERIAL1_TX_PIN);

  // Port 2: FDO2. begin() opens Serial2, waits 1.1 s for the sensor to start
  // and asks #VERS. A sensor that does not answer here is still polled in
  // loop(), so it is picked up when it is plugged in later.
  if (fdo2.begin(FDO2_BAUD, SERIAL2_RX_PIN, SERIAL2_TX_PIN)) stS2.good(millis());
  fdo2.setTimeout(FDO2_TIMEOUT_MS);

  // First status line right away, so the page can start storing data.
  uint32_t now = millis();
  sendStatus(now);
  lastStatusMs = lastProbeMs = lastDispMs = now;
  nextSlotMs = now + SLOT_MS;
}

// =================================================================================
void loop() {
  uint32_t now = millis();

  // 20 Hz slot. Deadline scheduling as in version 1: if the loop was late
  // (e.g. display drawing), the missed slots are SKIPPED, not caught up, so
  // seq still counts real time and the gap shows as missing samples.
  if ((int32_t)(now - nextSlotMs) >= 0) {
    uint32_t late = (now - nextSlotMs) / SLOT_MS;     // whole slots missed
    seq += late;
    nextSlotMs += (late + 1) * SLOT_MS;
    slotSeq = seq;                                     // this slot's number
    doSlot(now);
    seq++;                                             // next slot's number
  }

  // Serial sensors (both non-blocking).
  pumpHummingbird(now);
  serviceFdo2(now);

  // Housekeeping.
  if (now - lastProbeMs >= PROBE_MS)    { lastProbeMs  = now; probeI2c(); }
  if (now - lastStatusMs >= STATUS_MS)  { lastStatusMs = now; sendStatus(now); }
  if (now - lastDispMs >= DISPLAY_MS)   { lastDispMs   = now; updateDisplay(now); }
}
