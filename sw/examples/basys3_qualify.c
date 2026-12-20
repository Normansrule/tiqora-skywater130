// basys3_qualify.c — the board qualification program (fpga/basys3/qualify.py),
// and the program rung of the silicon bring-up ladder (sw/demoboard/tpboot.py).
//
// Baked into the qualification bitstream (make -C fpga/basys3 bit-qualify or
// bit-open-qualify). On a Tiny Tapeout demo board it is linked for RAM and
// sent through the boot ROM instead (make -C sw demoboard). It waits for the
// host and answers three commands on the serial port, so the host never races
// the reset:
//
//   'q'  run the checks below and print one line each, then "done"
//   't'  print "t <timebase>" read the moment the byte arrived; the host sends
//        two of these some seconds apart and checks the board clock against
//        its own (the 100 MHz oscillator divided to the 50 MHz chip clock)
//   'c'  hardware capture: enable capture channel CAP_CH (ui_in[4]) on both
//        edges, empty the queue, print "c ready"; then wait (up to two
//        seconds) for two events and print each as "cap R <dt>" or
//        "cap F <dt>", dt the event's timestamp in ticks after "c ready" was
//        printed, then "c done <events>". The host drives ui_in[4] high, then
//        low, and checks the order and the spacing against its own clock.
//        Nothing is printed while the host drives the pin: the events wait in
//        the hardware queue, stamped on the clock the edge arrived.
//   any other byte: "? <hex>"
//
// Until the first byte arrives it prints "QUAL ready" every half second.
// Every line of the 'q' transcript is fixed: qualify.py and tb_basys3.sv
// (+MODE=qualify) compare it with QUAL_EXPECT, character for character.
#include <stdint.h>
#include "../tiqora.h"
#include "../tp_io.h"
#include "../tp_apps.h"
#include "../tp_printf.h"

#ifndef HALF_SECOND
#define HALF_SECOND (TP_TICKS_PER_SECOND / 2u)
#endif

#ifdef TP_DEMOBOARD
// tpboot.py talks to the chip at 9600 baud by clocking it at 9600 x 434 and
// leaving the UART divider at its reset value, 434. This program writes
// BAUD_DIV into the divider, so for the demo board it must come out as 434.
_Static_assert(BAUD_DIV == 434, "demo-board build: BAUD_DIV must stay 434 (TP_CLK_HZ = 434 x TP_BAUD)");
#endif
#define RAM_WORDS 256u
#define RAM_TEST  ((volatile uint32_t *)(TP_PSRAM_BASE + 0x4000u))   // clear of .data and the stack

int32_t  counter = 41;               // .data: must arrive as 41
uint32_t zeroed[4];                  // .bss:  must arrive as zero

static int32_t fib(int32_t n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }   // stack
static int32_t twice(int32_t x) { return x * 2; }
static int32_t (*volatile op)(int32_t) = twice;                                  // indirect call

static void yn(const char *name, int ok) { tp_printf("%s %c\n", name, ok ? 'Y' : 'N'); }

static void checks(void) {
    tp_printf("QUAL 1\n");
    counter++;
    tp_printf("data %d\n", (int)counter);
    tp_printf("bss %u\n", (unsigned)(zeroed[0] | zeroed[1] | zeroed[2] | zeroed[3]));

    volatile int32_t a = -1234, b = 56;          // volatile: real mul/div calls
    tp_printf("mul %d\n", (int)(a * b));
    tp_printf("div %d\n", (int)(a / b));
    tp_printf("mod %d\n", (int)(a % b));
    tp_printf("fib %d\n", (int)fib(12));
    tp_printf("fn %d\n", (int)op(21));

    // the external RAM path: QSPI controller, then the emulator (or the Pmod)
    uint32_t bad = 0;
    for (uint32_t i = 0; i < RAM_WORDS; i++) RAM_TEST[i] = 0x9E3779B9u * (i + 1u);
    for (uint32_t i = 0; i < RAM_WORDS; i++) bad += RAM_TEST[i] != 0x9E3779B9u * (i + 1u);
    yn("ram", bad == 0);

    // Xpulse: park the core for exactly 1000 ticks
    uint32_t t0 = tp_time();
    tp_wait(t0 + 1000u);
    uint32_t dt = tp_time() - t0;
    yn("wait", dt >= 1000u && dt < 1200u);

    // the event queue: a software mark comes back with its tag and timestamp
    while (!TP_STAT_EMPTY(tp_stat())) (void)tp_pop();
    uint32_t ts = tp_mark(5);
    uint32_t ev = tp_pop();
    yn("mark", TP_EVT_IS_SOFTWARE(ev) && TP_EVT_CHANNEL(ev) == 5u
               && TP_EVT_TIMESTAMP(ev) == (ts & TP_TS_MASK) && TP_STAT_EMPTY(tp_stat()));

    // five deadlines on TRIG0 (LED 0), 1000 ticks apart: none may fire late
    yn("train", tp_pulse_train(0, tp_time() + 2000u, 1000u, 100u, 5u));
    yn("late", !TP_STAT_LATE(tp_stat()));

    tp_printf("done\n");
}

#define CAP_CH 4u                    // ui_in[4]: free on the demo board and on the Basys 3 harness

static void capture(void) {
    tp_cfg((1u << CAP_CH) | (1u << 16));         // channel 4, both edges
    while (!TP_STAT_EMPTY(tp_stat())) (void)tp_pop();
    uint32_t t0 = tp_time();
    tp_printf("c ready\n");
    while (TP_STAT_COUNT(tp_stat()) < 2u && tp_time() - t0 < 2u * TP_TICKS_PER_SECOND) { }
    int n = 0;
    while (!TP_STAT_EMPTY(tp_stat()) && n < 4) {
        uint32_t ev = tp_pop();
        n++;
        if (TP_EVT_IS_SOFTWARE(ev) || TP_EVT_CHANNEL(ev) != CAP_CH) tp_printf("cap ? %x\n", (unsigned)ev);
        else tp_printf("cap %c %u\n", TP_EVT_RISING(ev) ? 'R' : 'F',
                       (unsigned)((TP_EVT_TIMESTAMP(ev) - t0) & TP_TS_MASK));
    }
    tp_cfg(0);
    tp_printf("c done %d\n", n);
}

int main(void) {
    UART_DIV = BAUD_DIV;
    GPIO_SEL = PIN_UART_TX | PIN_TRIG0;  // UART TX and TRIG0 on their functions

    uint32_t next = tp_time();
    while (!uart_ready()) {          // announce until the host speaks
        if ((int32_t)(tp_time() - next) >= 0) { tp_printf("QUAL ready\n"); next += HALF_SECOND; }
    }
    for (;;) {
        while (!uart_ready()) { }
        uint32_t now = tp_time();
        char c = (char)UART_DATA;
        if (c == 'q')      checks();
        else if (c == 't') tp_printf("t %u\n", (unsigned)now);
        else if (c == 'c') capture();
        else               tp_printf("? %x\n", (unsigned)(uint8_t)c);
    }
}
