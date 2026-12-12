// =============================================================================
// PinConfig.h - PressChamber version 2 pin map for the LilyGo T-Display S3
// =============================================================================
//
// Same GPIO assignment as the AllFlusher project
// (github.com/Teknosofen/AllFlusher, firmware/display/include/PinConfig.h), so
// its FDO2 and ABP drivers and its wiring can be reused unchanged.
//
// Header positions, board seen from the DISPLAY side (docs/diagrams/wiring-v2.svg):
//   P1 (left,  top->bottom): GND, GND, 43, 44, 18, 17, 21, 16, NC, GND, GND, 3V
//   P2 (right, top->bottom): 3V, 1, 2, 3, 10, 11, 12, 13, NC, NC, GND, 5V
//
// All GPIOs are 3.3 V and NOT 5 V tolerant. The Hummingbird (5 V UART) goes
// through a BSS138 level shifter; the FDO2 (3.0 V UART) is wired directly with
// 1 kOhm in the line to its RX.
// =============================================================================

#pragma once

// ---- I2C bus 0 (Wire): Adafruit ADS1115 (product 1085) + galvanic O2 cell ----
// The ADS1115 breakout's own 10 kOhm pull-ups (to its VDD = 3V3) serve this bus.
#define I2C0_SDA_PIN   43
#define I2C0_SCL_PIN   44

// ---- I2C bus 1 (Wire1): Honeywell ABPMANV150PG2A3 vessel pressure sensor -----
// The ABP has no pull-ups: 4.7 kOhm from each line to 3V3 are on the wiring.
#define I2C1_SDA_PIN   10
#define I2C1_SCL_PIN   11

// Both buses run in fast mode, as in AllFlusher.
#define I2C_CLOCK_HZ   400000

// ---- Serial1: Hummingbird O2 sensor (via the level shifter) ------------------
#define SERIAL1_TX_PIN 17   // -> shifter LV1 -> HV1 -> Hummingbird RX
#define SERIAL1_RX_PIN 18   // <- shifter LV2 <- HV2 <- Hummingbird TX
#define HUMMINGBIRD_BAUD 19200

// ---- Serial2: PyroScience FDO2 optical O2 sensor ------------------------------
#define SERIAL2_TX_PIN 12   // -> 1 kOhm -> FDO2 RX (max 3.3 V!)
#define SERIAL2_RX_PIN 13   // <- FDO2 TX
#define FDO2_BAUD      19200

// ---- On-board parts of the T-Display S3 (not on the headers) -----------------
#define DISPLAY_POWER_PIN 15   // must be driven HIGH to power the LCD
#define BUTTON_BOOT_PIN    0   // "Boot" key (GPIO0)
#define BUTTON_KEY2_PIN   14   // second key (GPIO14)

// ---- I2C addresses --------------------------------------------------------------
#define ADS1115_ADDR   0x48    // ADDR pin soldered to GND
#define ABP_ADDR       0x28    // fixed by the ABP part number ("...2A3")
