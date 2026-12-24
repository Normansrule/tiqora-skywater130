// tp_periph_plus.h — the watchdog, the two pulse-width modulation (PWM)
// channels and the serial peripheral interface (SPI) master from C. Pairs
// with tp_io.h.
//
// These registers exist only in builds with TIQORA_PERIPH_PLUS defined (the
// general sky130 / FPGA builds; docs/PERIPH.md). On the Tiny Tapeout tile
// they read 0 and ignore writes, so tp_wdog_present() tells the two apart.
#ifndef TP_PERIPH_PLUS_H
#define TP_PERIPH_PLUS_H
#include <stdint.h>
#include "tp_io.h"

#define WDOG_CTRL      TP_PERIPH[9]    // 0x24: bit 0 EN, 1 FIRED, 7:4 TO
#define WDOG_KICK      TP_PERIPH[10]   // 0x28: write TP_WDOG_KEY
#define PWM_CTRL       TP_PERIPH[11]   // 0x2C: enables, prescaler, pins
#define PWM0           TP_PERIPH[12]   // 0x30: {DUTY, TOP} of channel 0
#define PWM1           TP_PERIPH[13]   // 0x34: {DUTY, TOP} of channel 1
#define SPI_CTRL       TP_PERIPH[14]   // 0x38: divider, mode, pins; bit 31 BUSY
#define SPI_DATA       TP_PERIPH[15]   // 0x3C: write starts a transfer; read the byte

#define TP_WDOG_EN     (1u << 0)
#define TP_WDOG_FIRED  (1u << 1)
#define TP_WDOG_KEY    0xA5u
#define TP_WDOG_TO(c)  (((c) >> 4) & 15u)
#define TP_SPI_BUSY    (1u << 31)
#define TP_SPI_EN      (1u << 10)

// ---- watchdog ----------------------------------------------------------
// Start it: the chip resets unless tp_wdog_kick() comes within
// 2^(11+to) clocks (to 0..15: 41 us .. 1.34 s at 50 MHz). Once started it
// cannot be stopped or slowed except by a reset.
static inline void tp_wdog_start(uint32_t to) { WDOG_CTRL = ((to & 15u) << 4) | TP_WDOG_EN; }
static inline void tp_wdog_kick(void)         { WDOG_KICK = TP_WDOG_KEY; }
// 1 if the last reset came from the watchdog (cleared by tp_wdog_clear_fired
// or the external reset).
static inline int  tp_wdog_fired(void)        { return (WDOG_CTRL & TP_WDOG_FIRED) != 0u; }
// (keeps TO: a store to WDOG_CTRL while EN is 0 also writes TO)
static inline void tp_wdog_clear_fired(void)  { WDOG_CTRL = (WDOG_CTRL & 0xF0u) | TP_WDOG_FIRED; }
static inline int  tp_wdog_running(void)      { return (WDOG_CTRL & TP_WDOG_EN) != 0u; }
// TO reads 15 after reset, 0 where there is no watchdog.
static inline int  tp_wdog_present(void)      { return WDOG_CTRL != 0u; }
// Reset the chip now (any kick value but the key does it while running).
static inline void __attribute__((noreturn)) tp_wdog_reset_now(void) {
    if (!tp_wdog_running()) tp_wdog_start(0u);
    WDOG_KICK = 0u;
    for (;;) { }
}

// ---- PWM ---------------------------------------------------------------
// Channel ch (0 or 1): a period of top+1 ticks, high for the first duty of
// them (0: always low, > top: always high). A tick is 2^pre clocks, shared
// by both channels. New values take effect at the end of the current
// period, so a period is never cut short or doubled.
static inline void tp_pwm_set(uint32_t ch, uint32_t top, uint32_t duty) {
    uint32_t v = ((duty & 0xFFFFu) << 16) | (top & 0xFFFFu);
    if (ch) PWM1 = v; else PWM0 = v;
}
static inline void tp_pwm_prescale(uint32_t pre) {
    PWM_CTRL = (PWM_CTRL & ~(7u << 4)) | ((pre & 7u) << 4);
}
static inline void tp_pwm_enable(uint32_t ch, int on) {
    uint32_t m = 1u << (ch & 1u);
    PWM_CTRL = on ? (PWM_CTRL | m) : (PWM_CTRL & ~m);
}
// Show channel ch on uo_out[pin] in place of that pin's built-in function,
// and select the function on that pin. tp_pwm_unroute gives the pin its own
// function back.
static inline void tp_pwm_route(uint32_t ch, uint32_t pin) {
    uint32_t sh = 8u + 4u * (ch & 1u);
    PWM_CTRL = (PWM_CTRL & ~(15u << sh)) | ((8u | (pin & 7u)) << sh);
    pins_use_function(1u << (pin & 7u));
}
static inline void tp_pwm_unroute(uint32_t ch) {
    PWM_CTRL &= ~(15u << (8u + 4u * (ch & 1u)));
}
// ---- SPI master ----------------------------------------------------------
// Hardware SPI, 8 bits per transfer, most significant bit first. SCK runs at
// f_clk / (2 (div+1)): div 1 is 12.5 MHz at 50 MHz, div 3 (the reset value)
// 6.25 MHz. mode is the usual SPI mode 0..3 (bit 1 CPOL, bit 0 CPHA). SCK
// and MOSI appear on uo_out[sck] and uo_out[mosi] in place of those pins'
// functions; MISO is read from ui_in[miso]. A transfer reads MISO correctly
// for div >= 1 (docs/PERIPH.md); div 0 (25 MHz) is for writing only. The
// chip select is any GPIO pin: drive it with GPIO_CLR / GPIO_SET around the
// transfers. sw/tp_spi.h is the software SPI for builds without this block.
static inline void tp_spi_begin(uint32_t div, uint32_t mode, uint32_t sck, uint32_t mosi, uint32_t miso) {
    while (SPI_CTRL & TP_SPI_BUSY) { }  // a store while busy would be ignored
    SPI_CTRL = (div & 0xFFu) | ((mode >> 1) & 1u) << 8 | (mode & 1u) << 9 | TP_SPI_EN
             | (sck & 7u) << 12 | (mosi & 7u) << 16 | (miso & 7u) << 20;
    pins_use_function((1u << (sck & 7u)) | (1u << (mosi & 7u)));
}
// Stop showing SCK and MOSI; the pins get their own functions back.
static inline void tp_spi_end(void) {
    while (SPI_CTRL & TP_SPI_BUSY) { }
    SPI_CTRL = SPI_CTRL & ~(TP_SPI_EN | TP_SPI_BUSY);
}
static inline int tp_spi_busy(void) { return (SPI_CTRL & TP_SPI_BUSY) != 0u; }
// Send one byte and return the byte received meanwhile.
static inline uint8_t tp_spi_transfer(uint8_t out) {
    while (SPI_CTRL & TP_SPI_BUSY) { }
    SPI_DATA = out;
    uint32_t v;
    do { v = SPI_DATA; } while (v & TP_SPI_BUSY);
    return (uint8_t)v;
}
// SPI_CTRL reads 3 (the divider) after reset, 0 where there is no SPI block.
static inline int tp_spi_present(void) { return SPI_CTRL != 0u; }
#endif
