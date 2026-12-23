// tp_periph_plus.h — the watchdog and the two pulse-width modulation (PWM)
// channels from C. Pairs with tp_io.h.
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

#define TP_WDOG_EN     (1u << 0)
#define TP_WDOG_FIRED  (1u << 1)
#define TP_WDOG_KEY    0xA5u
#define TP_WDOG_TO(c)  (((c) >> 4) & 15u)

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
#endif
