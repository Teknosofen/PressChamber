// =============================================================================
// PressChamber version 2 - HARDWARE BRING-UP firmware for the LilyGo T-Display S3
// =============================================================================
//
// FW id: presschamber-2.0.0-hwtest
//
// This is NOT the version 2 recorder (that is src/esp32/main.cpp, environment
// t_display_s3). This test is environment t_display_s3_hwtest:
//     pio run -e t_display_s3_hwtest -t upload
// It is a self-test to use while the hardware is being wired: it
// shows, on the board's display and on the USB serial port, whether every part
// of docs/diagrams/wiring-v2.svg answers.
//
// Every 500 ms it:
//   1. scans I2C bus 0 (GPIO43/44) and bus 1 (GPIO10/11) and lists the
//      addresses that answer (expected: 0x48 on bus 0, 0x28 on bus 1);
//   2. reads the ADS1115 (0x48): AIN0-AIN1 differential, PGA +-0.256 V,
//      64 SPS continuous = config 0x0A63, shown in mV (the O2 cell);
//   3. reads the Honeywell ABP (0x28): status bits and pressure in kPa;
//   4. shows how many bytes arrived on Serial1 (Hummingbird) and the last
//      complete text line;
//   5. every 2 s sends "#VERS\r" to the FDO2 on Serial2 (a read-only version
//      query that does not change any sensor setting) and shows its reply,
//      the number of bytes received and the last bytes in hex.
//
// At start-up (before the UARTs start) it also checks the idle level of the
// FDO2 lines with the internal pull-downs: GPIO13 should read HIGH (driven by
// the FDO2 TX). This tells "not powered / not wired" from "TX and RX swapped".
// Press the board's RST key to repeat that check after changing the wiring.
//
// The same values are printed on the USB serial port (Serial Monitor,
// "pio device monitor -e t_display_s3_hwtest").
//
// Pins: src/esp32/PinConfig.h (AllFlusher pin map; found through -I src/esp32). Display: TFT_eSPI with the
// project's include/TFT_eSPI_Setup.h (copied from AllFlusher).
// =============================================================================

#include <Arduino.h>
#include <Wire.h>
#include <TFT_eSPI.h>
#include "PinConfig.h"

// ---- Firmware identification --------------------------------------------------
static const char *FW_ID = "presschamber-2.0.0-hwtest";

// ---- Display ---------------------------------------------------------------------
// Landscape (rotation 1): 320 x 170 pixels. Font 2 is 16 px high, so one text
// row every 18 px gives 9 rows.
static TFT_eSPI tft = TFT_eSPI();
static const int ROW_H = 18;

// ---- ADS1115 registers and settings (TI datasheet SBAS444E) -----------------------
static const uint8_t  ADS_REG_CONVERSION = 0x00;   // latest result, 16-bit two's complement
static const uint8_t  ADS_REG_CONFIG     = 0x01;   // configuration register
// 0x0A63 = MUX 000 (AIN0-AIN1), PGA 101 (+-0.256 V), MODE 0 (continuous),
//          DR 011 (64 SPS), comparator off (COMP_QUE 11).
static const uint16_t ADS_CONFIG_O2      = 0x0A63;
static const float    ADS_MV_PER_LSB     = 0.0078125f; // 256 mV / 32768

// ---- Honeywell ABP (ABPMANV150PG2A3) conversion, same as AllFlusher ---------------
// 14-bit output, 10-90 % transfer function: 1638 counts = 0 psi,
// 1638 + 13107 counts = 150 psi.
static const float ABP_COUNTS_MIN   = 1638.0f;
static const float ABP_COUNTS_SPAN  = 13107.2f;
static const float ABP_RANGE_PSI    = 150.0f;
static const float KPA_PER_PSI      = 6.89476f;

// ---- Bring-up state -----------------------------------------------------------------
static bool     adsConfigured   = false;   // config 0x0A63 written and read back
static uint32_t s1Bytes         = 0;       // bytes received from the Hummingbird
static String   s1Line;                    // line being assembled (Serial1)
static String   s1LastLine      = "-";     // last complete Hummingbird line
static String   s2Line;                    // line being assembled (Serial2)
static String   s2LastLine      = "-";     // last complete FDO2 reply
static uint32_t s2Bytes         = 0;       // bytes received from the FDO2 (any, even garbage)
static String   s2LastHex       = "-";     // the last few FDO2 bytes in hex (shows baud errors)
static String   s2LineCheck     = "?";     // idle levels of GPIO12/13 measured at start-up
static uint32_t lastReportMs    = 0;       // time of the last 500 ms report
static uint32_t lastFdo2QueryMs = 0;       // time of the last #VERS query

// -----------------------------------------------------------------------------------
// i2cPresent - true if a device ACKs its address on the given bus.
// An empty write (address only) is the usual I2C "ping".
// -----------------------------------------------------------------------------------
static bool i2cPresent(TwoWire &bus, uint8_t addr) {
  bus.beginTransmission(addr);
  return bus.endTransmission() == 0;
}

// -----------------------------------------------------------------------------------
// scanBus - list all addresses (0x08-0x77) that answer on a bus, as "0x28 0x48".
// -----------------------------------------------------------------------------------
static String scanBus(TwoWire &bus) {
  String found;
  for (uint8_t a = 0x08; a <= 0x77; a++) {
    if (i2cPresent(bus, a)) {
      char buf[6];
      snprintf(buf, sizeof buf, "0x%02X", a);
      if (found.length()) found += ' ';
      found += buf;
    }
  }
  return found.length() ? found : String("none");
}

// -----------------------------------------------------------------------------------
// adsWriteReg / adsReadReg - 16-bit register access on the ADS1115 (MSB first).
// Reading needs the register pointer set first, then a 2-byte read.
// -----------------------------------------------------------------------------------
static bool adsWriteReg(uint8_t reg, uint16_t value) {
  Wire.beginTransmission(ADS1115_ADDR);
  Wire.write(reg);
  Wire.write((uint8_t)(value >> 8));
  Wire.write((uint8_t)(value & 0xFF));
  return Wire.endTransmission() == 0;
}

static bool adsReadReg(uint8_t reg, uint16_t &value) {
  Wire.beginTransmission(ADS1115_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission() != 0) return false;            // no ACK: not there
  if (Wire.requestFrom((uint8_t)ADS1115_ADDR, (uint8_t)2) != 2) return false;
  value = ((uint16_t)Wire.read() << 8) | Wire.read();
  return true;
}

// -----------------------------------------------------------------------------------
// adsSetup - write the O2-cell configuration and read it back to verify.
// Bit 15 (OS) reads differently from what is written, so it is masked out.
// -----------------------------------------------------------------------------------
static bool adsSetup() {
  uint16_t readBack = 0;
  if (!adsWriteReg(ADS_REG_CONFIG, ADS_CONFIG_O2)) return false;
  if (!adsReadReg(ADS_REG_CONFIG, readBack)) return false;
  return (readBack & 0x7FFF) == (ADS_CONFIG_O2 & 0x7FFF);
}

// -----------------------------------------------------------------------------------
// readAbp - one 2-byte read from the ABP on Wire1 (the sensor measures
// continuously, no command needed). Status bits: 0 = valid, 1 = command mode,
// 2 = stale (no new value since the last read), 3 = diagnostic fault.
// -----------------------------------------------------------------------------------
static bool readAbp(uint8_t &status, float &kPa) {
  if (Wire1.requestFrom((uint8_t)ABP_ADDR, (uint8_t)2) != 2) return false;
  uint8_t msb = Wire1.read();
  uint8_t lsb = Wire1.read();
  status = msb >> 6;
  uint16_t counts = ((uint16_t)(msb & 0x3F) << 8) | lsb;
  kPa = (counts - ABP_COUNTS_MIN) * ABP_RANGE_PSI / ABP_COUNTS_SPAN * KPA_PER_PSI;
  return true;
}

// -----------------------------------------------------------------------------------
// pumpSerial - move received characters into a line buffer; on CR or LF the
// line is complete and copied to *last. Non-printable characters become '.',
// and very long lines are cut so a wrong baud rate cannot fill the memory.
// -----------------------------------------------------------------------------------
static void pumpSerial(HardwareSerial &port, String &line, String &last, uint32_t *byteCount,
                       String *hexTail = nullptr) {
  while (port.available()) {
    char c = (char)port.read();
    if (byteCount) (*byteCount)++;
    // Optional hex log of the last 8 bytes: if bytes arrive but never form a
    // readable line, the hex shows it (wrong baud rate gives random values).
    if (hexTail) {
      char hx[4];
      snprintf(hx, sizeof hx, "%02X ", (uint8_t)c);
      if (*hexTail == "-") *hexTail = "";
      *hexTail += hx;
      if (hexTail->length() > 24) *hexTail = hexTail->substring(hexTail->length() - 24);
    }
    if (c == '\r' || c == '\n') {
      if (line.length()) { last = line; line = ""; }
    } else if (line.length() < 60) {
      line += (c >= 32 && c < 127) ? c : '.';
    }
  }
}

// -----------------------------------------------------------------------------------
// idleLevel - read a pin with the internal pull-DOWN on. A UART line idles HIGH,
// so a pin that still reads HIGH against the pull-down is being driven by a
// powered transmitter. A pin that reads LOW has nothing driving it: not wired,
// sensor not powered, or the transmitter is on the other pin.
// Only used in setup(), before the UART takes the pins over.
// -----------------------------------------------------------------------------------
static int idleLevel(int pin) {
  pinMode(pin, INPUT_PULLDOWN);
  delay(5);                                  // let the line settle
  int highCount = 0;
  for (int i = 0; i < 20; i++) {             // 20 reads over ~2 ms: a UART at idle
    highCount += digitalRead(pin);           // stays high the whole time
    delayMicroseconds(100);
  }
  pinMode(pin, INPUT);                       // leave the pin neutral for the UART
  return highCount >= 18 ? 1 : 0;
}

// -----------------------------------------------------------------------------------
// checkFdo2Lines - judge the FDO2 wiring from the idle levels of GPIO13 (should
// carry the FDO2 TX) and GPIO12 (goes to the FDO2 RX, nothing drives it).
// -----------------------------------------------------------------------------------
static String checkFdo2Lines() {
  int rx = idleLevel(SERIAL2_RX_PIN);        // GPIO13 <- FDO2 TX
  int tx = idleLevel(SERIAL2_TX_PIN);        // GPIO12 -> 1 kOhm -> FDO2 RX
  String s = String("GPIO13=") + (rx ? "H" : "L") + " GPIO12=" + (tx ? "H" : "L") + ": ";
  if (rx && !tx)      s += "OK, FDO2 TX drives GPIO13";
  else if (!rx && tx) s += "TX/RX SWAPPED? FDO2 TX is on GPIO12";
  else if (rx && tx)  s += "both high (wiring ok? check)";
  else                s += "NO SIGNAL: FDO2 not powered / not wired";
  return s;
}

// -----------------------------------------------------------------------------------
// showRow - write one text row on the display, padded so old text is erased.
// -----------------------------------------------------------------------------------
static void showRow(int row, uint16_t colour, const String &text) {
  tft.setTextColor(colour, TFT_BLACK);
  tft.setTextPadding(tft.width());
  tft.drawString(text, 4, 4 + row * ROW_H, 2);
}

// ===================================================================================
void setup() {
  // USB CDC serial (native USB port); no baud rate needed. Short wait so the
  // first lines are not lost while the PC enumerates the port.
  Serial.begin();
  delay(1500);

  // Display power on (GPIO15) and backlight pin set up as an output before the
  // library starts - same order as AllFlusher, which avoids a harmless
  // "IO 38 is not set as GPIO" message from the Arduino-ESP32 core.
  pinMode(DISPLAY_POWER_PIN, OUTPUT);
  digitalWrite(DISPLAY_POWER_PIN, HIGH);
  pinMode(TFT_BL, OUTPUT);
  tft.init();
  tft.setRotation(1);                 // landscape, 320 x 170
  tft.fillScreen(TFT_BLACK);
  showRow(0, TFT_CYAN, String("PressChamber v2 ") + FW_ID);

  // Both I2C buses, 400 kHz.
  Wire.begin(I2C0_SDA_PIN, I2C0_SCL_PIN, I2C_CLOCK_HZ);
  Wire1.begin(I2C1_SDA_PIN, I2C1_SCL_PIN, I2C_CLOCK_HZ);

  // FDO2 wiring check: must run BEFORE Serial2.begin() takes the pins.
  // Printed once here and repeated in every report line.
  s2LineCheck = checkFdo2Lines();
  Serial.printf("# FDO2 line check: %s\n", s2LineCheck.c_str());

  // Both sensor UARTs, 19200 8N1, on the AllFlusher pins.
  Serial1.begin(HUMMINGBIRD_BAUD, SERIAL_8N1, SERIAL1_RX_PIN, SERIAL1_TX_PIN);
  Serial2.begin(FDO2_BAUD, SERIAL_8N1, SERIAL2_RX_PIN, SERIAL2_TX_PIN);

  // Configure the ADS1115 for the O2 cell (retried in loop() if it fails here).
  adsConfigured = adsSetup();

  // The FDO2 needs about 1 s after power-up before it answers; the first query
  // is sent from loop() after that.
  lastFdo2QueryMs = millis();

  Serial.printf("# %s ready\n", FW_ID);
}

// ===================================================================================
void loop() {
  // Collect serial characters continuously, so nothing overflows between reports.
  pumpSerial(Serial1, s1Line, s1LastLine, &s1Bytes);
  pumpSerial(Serial2, s2Line, s2LastLine, &s2Bytes, &s2LastHex);

  uint32_t now = millis();

  // FDO2: read-only version query every 2 s ("#VERS" + CR, as in the AllFlusher driver).
  if (now - lastFdo2QueryMs >= 2000) {
    lastFdo2QueryMs = now;
    Serial2.print("#VERS\r");
  }

  // Report every 500 ms.
  if (now - lastReportMs < 500) return;
  lastReportMs = now;

  // 1. I2C scans.
  String bus0 = scanBus(Wire);
  String bus1 = scanBus(Wire1);

  // 2. ADS1115 / O2 cell (re-try the configuration if it was not accepted yet).
  if (!adsConfigured) adsConfigured = adsSetup();
  String o2;
  uint16_t raw;
  if (adsConfigured && adsReadReg(ADS_REG_CONVERSION, raw)) {
    o2 = String((int16_t)raw * ADS_MV_PER_LSB, 3) + " mV";
  } else {
    o2 = "no ADS1115 at 0x48";
  }

  // 3. ABP pressure.
  String press;
  uint8_t st;
  float kPa;
  // Ping first: reading from an absent device makes the core print an
  // "[E] Wire.cpp ... i2cRead returned Error -1" line every time.
  if (i2cPresent(Wire1, ABP_ADDR) && readAbp(st, kPa)) {
    static const char *stName[] = {"ok", "cmd mode", "stale", "FAULT"};
    press = String(kPa, 2) + " kPa (" + stName[st] + ")";
  } else {
    press = "no ABP at 0x28";
  }

  // Show on the display (rows 1-8) ...
  showRow(1, TFT_WHITE,  "I2C bus0 (43/44): " + bus0);
  showRow(2, TFT_WHITE,  "I2C bus1 (10/11): " + bus1);
  showRow(3, TFT_GREEN,  "O2 cell (ADS):  " + o2);
  showRow(4, TFT_GREEN,  "Pressure (ABP): " + press);
  showRow(5, TFT_YELLOW, "Hummingbird: " + String(s1Bytes) + " bytes");
  showRow(6, TFT_YELLOW, "  " + s1LastLine);
  showRow(7, TFT_ORANGE, "FDO2: " + String(s2Bytes) + " bytes  " + s2LineCheck.substring(0, 17));
  showRow(8, TFT_ORANGE, "  " + (s2LastLine != "-" ? s2LastLine : s2LastHex));

  // ... and on the USB serial port.
  Serial.printf("bus0=[%s] bus1=[%s] o2=%s p=%s s1=%lu '%s' fdo2=%lu bytes '%s' hex=[%s] (%s)\n",
                bus0.c_str(), bus1.c_str(), o2.c_str(), press.c_str(),
                (unsigned long)s1Bytes, s1LastLine.c_str(),
                (unsigned long)s2Bytes, s2LastLine.c_str(), s2LastHex.c_str(),
                s2LineCheck.c_str());
}
