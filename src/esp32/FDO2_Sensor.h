// =============================================================================
// FDO2_Sensor.h - driver for the PyroScience FDO2 optical oxygen sensor
// =============================================================================
//
// Origin: copied from Teknosofen's ParallelMixer project (include/FDO2_Sensor.h,
// last change e878604 "Pyroscience O2 sensor now has asynch com at a slow and
// settable sampling rate"). AllFlusher is derived from ParallelMixer with the
// FDO2 driver unchanged, so this is the same driver as in AllFlusher.
// Comments were added for PressChamber, plus these FIXES (to be copied back
// to ParallelMixer and AllFlusher):
//   * "#ERRO <code>" answers are decoded into getLastError() (new private
//     method handleErrorAnswer(), used by waitForResponse() and getAsyncResult());
//   * waitForResponse() really ends after a 100 ms gap inside an answer
//     (FDO2_GAP_TIMEOUT_MS), sets error -22 on a CRC mismatch, and sleeps
//     1 ms per idle loop instead of spinning.
// Everything else is the original code.
//
// The sensor (datasheet: docs/datasheets/FDO2_PyroScience_DataSheet_v21.pdf):
//   * UART, 19200 8N1 by default, 3.0 V logic, NOT 5 V tolerant (max 3.3 V).
//     In PressChamber v2 it is on Serial2: ESP32 TX = GPIO12 (through 1 kOhm
//     to the FDO2 RX), RX = GPIO13 (see PinConfig.h and docs/DESIGN_ver2.docx).
//   * ASCII command protocol: the host sends e.g. "#MOXY\r", the sensor
//     answers with a line starting with the same command, e.g.
//     "#MOXY <pO2 m-hPa> <temp m-degC> <status>\r". All numbers are integers
//     in thousandths (milli-units). Errors come back as "#ERRO <code>\r".
//   * Optional CRC (CRC-16 MODBUS) appended as ": <crc>" when enabled with #CRCE.
//
// Typical use in a main loop (non-blocking, as in AllFlusher):
//     FDO2_Sensor fdo2(Serial2);
//     fdo2.begin(19200, PIN_SERIAL2_RX, PIN_SERIAL2_TX);   // blocks ~1.1 s + one #VERS round trip
//     ...
//     if (!busy) busy = fdo2.startMeasurementAsync(true);    // send "#MRAW"
//     if (busy && fdo2.isResponseReady()) {                  // collect bytes, true on '\r'
//         FDO2_Sensor::MeasurementData d;
//         if (fdo2.getAsyncResult(d)) { ... d.oxygenPartialPressure_hPa ... }
//         busy = false;
//     }
//   (After an async timeout isResponseReady() returns false and clears the
//   pending flag itself, so a new measurement can be started.)
// =============================================================================

#ifndef FDO2_SENSOR_H
#define FDO2_SENSOR_H

#include <Arduino.h>          // String, millis(), delay()
#include <HardwareSerial.h>   // the UART the sensor is connected to

// Longest allowed pause between two characters of one answer, in ms. The
// sensor sends a whole line at once, so a longer gap means a cut-off line.
#define FDO2_GAP_TIMEOUT_MS 100

// ---- Status bits (field S of #MOXY / #MRAW), from the datasheet ----------------
// "FATAL" = the oxygen reading is invalid while the bit is set (see
// hasFatalError()). "WARNING" = reading usable but degraded. "ERROR" = an
// auxiliary sensor (pressure / humidity) failed; the O2 value itself is still
// reported, but %O2 conversions using ambient pressure are then unreliable.
#define FDO2_STATUS_DETECTOR_REDUCED    (1 << 0)  // WARNING: Detector amplification reduced
#define FDO2_STATUS_SIGNAL_TOO_LOW      (1 << 1)  // FATAL: O2 signal too low
#define FDO2_STATUS_SIGNAL_TOO_HIGH     (1 << 2)  // FATAL: O2 signal too high
#define FDO2_STATUS_REF_TOO_LOW         (1 << 3)  // FATAL: O2 reference too low
#define FDO2_STATUS_REF_TOO_HIGH        (1 << 4)  // FATAL: O2 reference too high
#define FDO2_STATUS_TEMP_FAILURE        (1 << 5)  // FATAL: Temperature sensor failure
#define FDO2_STATUS_HUMIDITY_HIGH       (1 << 7)  // WARNING: Humidity >90%RH
#define FDO2_STATUS_PRESSURE_FAILURE    (1 << 9)  // ERROR: Pressure sensor failure
#define FDO2_STATUS_HUMIDITY_FAILURE    (1 << 10) // ERROR: Humidity sensor failure

class FDO2_Sensor {
public:
    // One measurement result, already converted from milli-units to floats.
    // The first three fields come from both #MOXY and #MRAW; the "extended"
    // fields are only filled by #MRAW (measureOxygenRaw() or
    // startMeasurementAsync(true)) and are left untouched otherwise.
    struct MeasurementData {
        float oxygenPartialPressure_hPa;  // O2 partial pressure in hPa
        float temperature_C;                // Temperature in °C
        uint32_t status;                    // Status bits
        bool valid;                         // Overall validity flag

        // Extended data (from #MRAW command)
        float phaseShift_deg;               // Phase shift in degrees
        float signalIntensity_mV;           // Signal intensity in mV
        float ambientLight_mV;              // Ambient light in mV
        float ambientPressure_mbar;         // Ambient pressure in mbar
        float relativeHumidity_percent;     // Relative humidity in %
    };

    // Answer to #VERS (device identity) plus the unique id from #IDNR.
    // Note: getDeviceInfo() fills only the four #VERS fields; uniqueId is
    // filled separately by getUniqueId().
    struct DeviceInfo {
        uint8_t deviceId;          // D: device type id
        uint8_t numChannels;       // N: number of sensor channels
        uint16_t firmwareRevision; // R: firmware revision
        uint8_t sensorTypes;       // S: bit mask of the sensor types present
        uint64_t uniqueId;         // from #IDNR
    };

    // Constructor: only stores the UART reference (default Serial2) and sets
    // the default response timeout of 2000 ms. Nothing is sent yet.
    FDO2_Sensor(HardwareSerial& serial = Serial2);

    // ---- Initialization ----
    // Open the UART (with explicit pins on the ESP32 when both are >= 0),
    // wait 1.1 s for the module to power up, flush the input and send #VERS.
    // Returns true if the sensor answered: a cheap "is it connected?" test.
    bool begin(uint32_t baudRate = 19200, int8_t rxPin = -1, int8_t txPin = -1);
    // Close the UART.
    void end();

    // ---- Device information (all blocking: one command + wait for the answer) ----
    bool getDeviceInfo(DeviceInfo& info);   // #VERS
    bool getUniqueId(uint64_t& id);         // #IDNR
    bool indicateLogo();  // Flash LED 4 times for identification (#LOGO)

    // ---- Measurement commands (blocking, up to the timeout) ----
    bool measureOxygen(MeasurementData& data);     // #MOXY: pO2, temperature, status
    bool measureOxygenRaw(MeasurementData& data);  // Includes extended raw data (#MRAW)

    // ---- Asynchronous measurement (non-blocking) - use this in main loop ----
    // startMeasurementAsync: send #MRAW (includeRaw) or #MOXY and return at
    //   once; false if a measurement is already pending.
    // isResponseReady: read whatever bytes have arrived; true when the
    //   terminating '\r' came. On timeout (or > 512 chars) it clears the
    //   pending state, sets error -22 and returns false.
    // getAsyncResult: parse the collected line (CRC checked if enabled) and
    //   clear the pending state. Call only after isResponseReady() == true.
    bool startMeasurementAsync(bool includeRaw = true);  // Start async measurement
    bool isResponseReady();                               // Check if response received (non-blocking)
    bool getAsyncResult(MeasurementData& data);          // Parse result if ready

    // ---- Calibration commands (WARNING: These consume flash cycles!) ----
    // The FDO2 is factory calibrated; PressChamber does not call these.
    bool calibrateZeroOxygen();           // Calibrate at 0% O2 (#CALO)
    bool calibrateAtPartialPressure(float pO2_hPa);  // Calibrate at given pO2 (#CAHI, value in milli-hPa)

    // ---- Configuration ----
    bool setBaudRate(uint32_t baudRate);  // #BAUD, then switches the local UART too
    bool enableCRC(bool enable);          // Enable/disable CRC checking (#CRCE)
    bool enableBroadcast(uint16_t interval_ms);  // 100-10000 ms (#BCST: sensor sends results unasked)
    bool disableBroadcast();              // #BCST 0

    // ---- User memory (64 x 32-bit signed integers in flash) ----
    // Addresses 0..63; startAddr + count must not exceed 64.
    bool readUserMemory(uint8_t startAddr, uint8_t count, int32_t* values);         // #RDUM
    bool writeUserMemory(uint8_t startAddr, uint8_t count, const int32_t* values);  // #WRUM (uses flash cycles)

    // ---- Utility functions ----
    bool isMeasurementValid(const MeasurementData& data);  // valid flag set and no FATAL bit
    bool hasFatalError(uint32_t status);   // any of bits 1-5
    bool hasWarning(uint32_t status);      // bit 0 or bit 7
    String getStatusString(uint32_t status);  // "OK" or e.g. "WARN: High humidity (>90%); "
    // %O2 = 100 x pO2 / ambient pressure (both hPa = mbar).
    float convertToPercentO2(float pO2_hPa, float ambientPressure_mbar);

    // Timeout for one answer (blocking calls and the async timeout), ms.
    void setTimeout(uint32_t timeout_ms) { _timeout = timeout_ms; }

    // Last error code (0 = none; negative codes, see getLastErrorString()).
    int16_t getLastError() { return _lastError; }
    String getLastErrorString();

private:
    HardwareSerial& _serial;   // UART the sensor is on
    uint32_t _timeout;         // answer timeout in ms (default 2000)
    int16_t _lastError;        // last error code
    bool _crcEnabled;          // true after enableCRC(true): answers carry ": <crc>"

    // Async state tracking
    String _asyncResponse;     // characters collected so far (without the '\r')
    bool _asyncPending;        // a command was sent and its answer is not complete yet
    bool _asyncIncludeRaw;     // the pending command is #MRAW (else #MOXY)
    uint32_t _asyncStartTime;  // millis() when the pending command was sent

    // Command sending and response parsing
    bool sendCommand(const String& cmd);          // flush input, send cmd + '\r'
    bool waitForResponse(String& response);       // collect one line until '\r' or timeout
    bool parseResponse(const String& expected, const String& response);  // check prefix / #ERRO (currently unused)

    // CRC calculation (CRC-16-IBM / MODBUS)
    uint16_t calculateCRC16(const String& data);
    bool verifyCRC(const String& response);

    // Response parsing helpers
    bool parseDeviceInfo(const String& response, DeviceInfo& info);
    bool parseMeasurement(const String& response, MeasurementData& data, bool includeRaw);
    bool parseUniqueId(const String& response, uint64_t& id);
    bool parseError(const String& response, int16_t& errorCode);
    // true (and _lastError = the sensor's code) if response is "#ERRO <code>"
    bool handleErrorAnswer(const String& response);

    // Utility functions
    void clearSerialBuffer();                   // discard all bytes waiting in the UART
    int32_t parseSignedInt(const String& str);  // String::toInt()
    uint64_t parseUnsigned64(const String& str);  // decimal digits only, others skipped
};

#endif // FDO2_SENSOR_H
