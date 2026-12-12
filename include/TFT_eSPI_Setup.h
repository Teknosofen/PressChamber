// ---------------------------------------------------------------------------
// PressChamber: copied unchanged from the AllFlusher project
// (github.com/Teknosofen/AllFlusher, firmware/display/include/TFT_eSPI_Setup.h).
// Used only by the ESP32 environment [env:t_display_s3] in platformio.ini, which
// force-includes it (-include) together with -DUSER_SETUP_LOADED. The Nano build
// never sees it. Pins below are the T-Display S3 on-board display bus (GPIO5-9,
// 38-48), none of which PressChamber uses for sensors.
// ---------------------------------------------------------------------------
// TFT_eSPI_Setup.h - TFT_eSPI display configuration for the LilyGo T-Display S3
//
// Project-owned copy of TFT_eSPI 2.5.43 User_Setups/Setup206_LilyGo_T_Display_S3.h,
// the setup ParallelMixer selected by editing the library's User_Setup_Select.h.
// It is force-included from platformio.ini together with -DUSER_SETUP_LOADED, so
// the library's own User_Setup*.h files are not used and a library update or a
// clean of .pio/ cannot change the display configuration.
//
// ParallelMixer also included its edited User_Setup.h; that only added SPI
// settings (SPI_FREQUENCY, TFT_MISO/MOSI/SCLK), which the 8-bit parallel bus
// does not use, so they are left out here.

// ST7789 using 8-bit Parallel

#define USER_SETUP_ID 206

#define ST7789_DRIVER
#define INIT_SEQUENCE_3 // Using this initialisation sequence improves the display image

#define CGRAM_OFFSET
#define TFT_RGB_ORDER TFT_RGB  // Colour order Red-Green-Blue
//#define TFT_RGB_ORDER TFT_BGR // Colour order Blue-Green-Red

#define TFT_INVERSION_ON
// #define TFT_INVERSION_OFF

#define TFT_PARALLEL_8_BIT

#define TFT_WIDTH 170
#define TFT_HEIGHT 320

#define TFT_CS  6
#define TFT_DC  7
#define TFT_RST 5

#define TFT_WR 8
#define TFT_RD 9

#define TFT_D0 39
#define TFT_D1 40
#define TFT_D2 41
#define TFT_D3 42
#define TFT_D4 45
#define TFT_D5 46
#define TFT_D6 47
#define TFT_D7 48

#define TFT_BL 38
#define TFT_BACKLIGHT_ON HIGH

#define LOAD_GLCD
#define LOAD_FONT2
#define LOAD_FONT4
#define LOAD_FONT6
#define LOAD_FONT7
#define LOAD_FONT8
#define LOAD_GFXFF

#define SMOOTH_FONT
