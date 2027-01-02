// apps_demo.c — the two jobs in sw/tp_apps.h, run against a host bench.
//
// test/tb_apps.sv is the host (make apps). The conversation:
//   chip: apps                      host: 'w', then a 1000-tick wave on pin 5
//   chip: wave <r> <n> <sum> <high> <min> <max>
//   chip: train <start> <ok>        16 pulses, period 600, 150 high, on TRIG0
//   chip: min <start> <ok>          16 pulses at TP_TRAIN_MIN_PERIOD, 100 high
//   chip: short <ok>                16 pulses at half of it: must be late
//                                   host: 'm', a wave TP_WAVE_MIN_HALF high and low
//   chip: edge <r> <n> <sum> <high> <min> <max>
//                                   host: 'f', then a 60-tick wave on pin 5
//   chip: fast <r>                  too fast for the 2-event queue: lost
//   chip: done
#include <stdint.h>
#include "../tiqora.h"
#include "../tp_io.h"
#include "../tp_apps.h"

static void put_wave(int r, const tp_wave_t *w) {
    uart_puti(r);                 uart_putc(' ');
    uart_putu(w->periods);        uart_putc(' ');
    uart_putu(w->period_sum);     uart_putc(' ');
    uart_putu(w->high_sum);       uart_putc(' ');
    uart_putu(w->period_min);     uart_putc(' ');
    uart_putu(w->period_max);     uart_putc('\n');
}

int main(void) {
    UART_DIV = BAUD_DIV;
    GPIO_OUT = 0;
    GPIO_SEL = PIN_UART_TX | PIN_TRIG0;
    tp_wave_t w;
    static uint32_t buf[TP_WAVE_WORDS(8)];

    uart_puts("apps\n");
    (void)uart_getc();
    int r = tp_measure_wave(5, 8, 200000, buf, &w);
    uart_puts("wave "); put_wave(r, &w);

    uint32_t s = tp_time() + 2000;
    int ok = tp_pulse_train(0, s, 600, 150, 16);
    uart_puts("train "); uart_putu(s); uart_putc(' '); uart_putu(ok); uart_putc('\n');

    s = tp_time() + 2000;
    ok = tp_pulse_train(0, s, TP_TRAIN_MIN_PERIOD, 100, 16);
    uart_puts("min "); uart_putu(s); uart_putc(' '); uart_putu(ok); uart_putc('\n');

    s = tp_time() + 2000;
    ok = tp_pulse_train(0, s, TP_TRAIN_MIN_PERIOD / 2, 100, 16);
    uart_puts("short "); uart_putu(ok); uart_putc('\n');

    (void)uart_getc();
    r = tp_measure_wave(5, 8, 200000, buf, &w);
    uart_puts("edge "); put_wave(r, &w);

    (void)uart_getc();
    r = tp_measure_wave(5, 8, 200000, buf, &w);
    uart_puts("fast "); uart_puti(r); uart_putc('\n');

    uart_puts("done\n");
    return 0;
}
