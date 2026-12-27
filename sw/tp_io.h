// tp_io.h — GPIO and UART from C. Pairs with tiqora.h (the timing unit).
#ifndef TP_IO_H
#define TP_IO_H
#include <stdint.h>

#define TP_PERIPH    ((volatile uint32_t *)0x30000000u)
#define GPIO_OUT     TP_PERIPH[0]   // value on output pins in GPIO mode
#define GPIO_IN      TP_PERIPH[1]   // the eight input pins
#define GPIO_SEL     TP_PERIPH[2]   // 1 = pin shows its built-in function
#define UART_DATA    TP_PERIPH[3]
#define UART_STAT    TP_PERIPH[4]   // bit 0 TX_BUSY, 1 RX_VALID, 2 RX_OVERRUN,
                                    // 5:3 RX_LEVEL (general builds; 0 on the tile)
#define UART_DIV     TP_PERIPH[5]   // clocks per bit: BAUD_DIV below
#define GPIO_SET     TP_PERIPH[6]
#define GPIO_CLR     TP_PERIPH[7]
#define GPIO_XOR     TP_PERIPH[8]

// The chip's clock, the one number the software has to know. The timebase
// ticks once per clock (TP_TICKS_PER_SECOND) and the UART divides it down.
// 50 MHz is the Tiny Tapeout and Basys 3 clock; sw/demoboard/tpboot.py runs
// the chip at 9,600 x 434 = 4,166,400 Hz, so build for it with
// -DTP_CLK_HZ=4166400 -DTP_BAUD=9600 (the divider stays 434).
#ifndef TP_CLK_HZ
#define TP_CLK_HZ            50000000u
#endif
#ifndef TP_BAUD
#define TP_BAUD              115200u
#endif
#define TP_TICKS_PER_SECOND  TP_CLK_HZ
#ifndef BAUD_DIV                    // simulation builds pass -DBAUD_DIV=8
#define BAUD_DIV             ((TP_CLK_HZ + TP_BAUD / 2) / TP_BAUD)   // 434 at 50 MHz
#endif

// Output pins by built-in function, for GPIO_SEL (1 = built-in function, 0 = GPIO).
#define PIN_TRIG0      (1u << 0)
#define PIN_TRIG1      (1u << 1)
#define PIN_EVT        (1u << 2)
#define PIN_OVF        (1u << 3)
#define PIN_UART_TX    (1u << 4)
#define PIN_HALT       (1u << 5)
#define PIN_ILLEGAL    (1u << 6)
#define PIN_HEARTBEAT  (1u << 7)

// Change only the pins named in `mask`, leaving every other pin as it was.
// Writing GPIO_SEL directly replaces all eight at once: writing PIN_UART_TX
// alone would silently turn TRIG0 into a GPIO, and an armed trigger would
// then fire inside the chip without ever reaching its pin.
static inline void pins_use_function(uint32_t mask) { GPIO_SEL = GPIO_SEL | mask; }
static inline void pins_use_gpio(uint32_t mask)     { GPIO_SEL = GPIO_SEL & ~mask; }

static inline void uart_putc(char c) { while (UART_STAT & 1u) { } UART_DATA = (uint8_t)c; }
static inline int  uart_ready(void)  { return (UART_STAT >> 1) & 1u; }
static inline char uart_getc(void)   { while (!uart_ready()) { } return (char)UART_DATA; }
static inline void uart_flush(void)  { while (UART_STAT & 1u) { } }
// Bytes waiting in the receive queue, 0 to 4, in the general builds (the
// modes and peripherals builds, their macros and Basys 3). The Tiny Tapeout
// tile keeps one byte and reads 0 here: use uart_ready() there.
static inline unsigned uart_rx_level(void) { return (UART_STAT >> 3) & 7u; }

static inline void uart_puts(const char *s) { while (*s) uart_putc(*s++); }

// Unsigned decimal WITHOUT dividing. Tiqora has no hardware divider, so
// the obvious "v % 10, v / 10" loop costs two 32-step software divisions per
// digit — tens of thousands of clocks per number. Subtracting powers of ten
// takes at most 9 steps per digit.
static inline void uart_putu(uint32_t v) {
    static const uint32_t p10[10] = {1000000000u, 100000000u, 10000000u, 1000000u,
                                     100000u, 10000u, 1000u, 100u, 10u, 1u};
    int started = 0;
    for (int i = 0; i < 10; i++) {
        char d = '0';
        while (v >= p10[i]) { v -= p10[i]; d++; }
        if (d != '0' || started || i == 9) { uart_putc(d); started = 1; }
    }
}
static inline void uart_puti(int32_t v) {
    if (v < 0) { uart_putc('-'); uart_putu(-(uint32_t)v); } else uart_putu((uint32_t)v);
}
static inline void uart_puthex(uint32_t v) {
    for (int i = 28; i >= 0; i -= 4) uart_putc("0123456789abcdef"[(v >> i) & 15u]);
}
// Jump back into the boot ROM: the chip prints TP> and waits for a new
// program, like reset_usb_boot() on an RP2040.
static inline void __attribute__((noreturn)) tp_reboot_to_bootloader(void) {
    uart_flush();
    ((void (*)(void))0x40000000u)();
    __builtin_unreachable();
}
#endif
