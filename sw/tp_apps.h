// tp_apps.h — two ready-made timing jobs on top of the Xpulse instructions.
//
//   tp_pulse_train()   n pulses on a trigger pin, every edge on its
//                      programmed tick: PWM, stepper step pulses, camera
//                      or laser strobes, a test clock.
//   tp_measure_wave()  period, high time and period spread of a square
//                      wave on any input pin, from hardware timestamps:
//                      a frequency / duty-cycle meter.
//
// Header only and built from the instructions in tiqora.h, so it adds no
// logic to the chip (area cost 0: the RTL is unchanged). Tested end to end
// at the pins by make apps (test/tb_apps.sv runs sw/examples/apps_demo.c
// from flash and checks every edge against the bench's own clock).
#ifndef TP_APPS_H
#define TP_APPS_H

#include <stdint.h>
#include "tiqora.h"

// Event timestamps are the low 27 bits of the timebase (2.68 s at 50 MHz).
#define TP_TS_MASK 0x07FFFFFFu

// Shortest pulse-train period that keeps every edge on time, in ticks,
// for the code below compiled with -Os and run from flash at the default
// SCK = clk/2. The core re-arms the next deadline after it wakes on the
// current one, so a shorter period makes later edges late. Measured
// (make apps; the bench runs a train at exactly this period and one
// at half of it that must report late). Measured edge of failure, 16
// pulses: 143 ticks on time, 142 late (2026-12-08, sweep of the define
// through make apps); this value leaves about 40% for other code layouts.
#define TP_TRAIN_MIN_PERIOD 200u

// Shortest time between two edges that tp_capture_edges() keeps up with
// indefinitely, in ticks, under the same conditions (measured, make apps:
// the bench measures a square wave with this high and low time, and one
// at 60 ticks that must report TP_WAVE_LOST). Measured edge of failure:
// 335 ticks keeps up, 330 loses an edge (2026-12-08, same sweep); this
// value leaves about 20%. At 50 MHz that is a 62.5 kHz square wave.
#define TP_WAVE_MIN_HALF 400u

// Ticks from timestamp `earlier` to timestamp `later`, correct across the
// 27-bit wrap as long as the gap is under 2^27 ticks.
static inline uint32_t tp_ts_diff(uint32_t later, uint32_t earlier) {
    return (later - earlier) & TP_TS_MASK;
}

// Drive `n` pulses on trigger channel `ch` (0 or 1): each `high` ticks
// wide, rising on start, start + period, start + 2 * period, ...
//   1 <= high < period, high < 65,536 (the pulse-width register is 16 bits),
//   period >= TP_TRAIN_MIN_PERIOD, start far enough ahead to arm it.
// Both channels share one pulse width (TPW), so this sets it for both.
// Returns 1 when every edge landed on its tick and 0 when any fired late.
// It reads the sticky LATE flag (STAT bit 7), which only reset clears: if
// a deadline was already late before the call, it returns 0 too.
static inline int tp_pulse_train(uint32_t ch, uint32_t start, uint32_t period,
                                 uint32_t high, uint32_t n) {
    uint32_t t = start;
    tp_pw(high);
    for (uint32_t i = 0; i < n; i++) {
        tp_arm(t, ch);
        tp_wait(t);
        t += period;
    }
    tp_wait(t - period + high);          // the last pulse has ended
    return !TP_STAT_LATE(tp_stat());
}

typedef struct {
    uint32_t periods;      // full periods measured (rising edge to rising edge)
    uint32_t period_sum;   // their total length, ticks
    uint32_t high_sum;     // total high time within them, ticks
    uint32_t period_min;   // shortest single period, ticks
    uint32_t period_max;   // longest single period, ticks
} tp_wave_t;

#define TP_WAVE_OK       0
#define TP_WAVE_LOST    -1   // an edge was dropped: the wave is too fast
#define TP_WAVE_TIMEOUT -2   // the edges did not all come within `timeout` ticks
#define TP_WAVE_SHORT   -3   // the edges held fewer than the periods asked for

// Words of buffer tp_measure_wave() needs for `n` periods: a period runs
// rising edge to rising edge, and the first edge seen may be a falling one.
#define TP_WAVE_WORDS(n) (2u * (n) + 2u)

// Record the next `count` edges (both directions) of input pin `ch` (0-7)
// as raw event words in buf. Replaces every capture channel's setting and
// drops older queued events. The loop does nothing but drain the queue, so
// it keeps up with edges down to TP_WAVE_MIN_HALF ticks apart; the queue
// holds two, so a short burst of faster edges is fine. Returns TP_WAVE_LOST
// if the queue overflowed meanwhile (only detectable while the sticky
// overflow flag, STAT bit 6, was still clear at the start).
static inline int tp_capture_edges(uint32_t ch, uint32_t *buf, uint32_t count,
                                   uint32_t timeout) {
    tp_cfg((1u << ch) | (1u << 16));     // this pin, both edges
    while (!TP_STAT_EMPTY(tp_stat())) (void)tp_pop();
    uint32_t ovf0 = TP_STAT_OVERFLOW(tp_stat());
    uint32_t t0 = tp_time();
    for (uint32_t i = 0; i < count; ) {
        if (TP_STAT_EMPTY(tp_stat())) {
            if (tp_time() - t0 > timeout) return TP_WAVE_TIMEOUT;
            continue;
        }
        buf[i++] = tp_pop();
    }
    if (!ovf0 && TP_STAT_OVERFLOW(tp_stat())) return TP_WAVE_LOST;
    return TP_WAVE_OK;
}

// Turn `count` recorded edge events of pin `ch` into up to `n` periods.
// Software marks and other channels' events are skipped. Edges of one pin
// alternate, so two of the same direction in a row mean one was lost.
static inline int tp_wave_from_edges(uint32_t ch, const uint32_t *buf, uint32_t count,
                                     uint32_t n, tp_wave_t *w) {
    uint32_t last_rise = 0, last_fall = 0, prev_pol = 2u;
    int      have_rise = 0;
    w->periods = 0; w->period_sum = 0; w->high_sum = 0;
    w->period_min = 0xFFFFFFFFu; w->period_max = 0;
    for (uint32_t i = 0; i < count && w->periods < n; i++) {
        uint32_t e = buf[i];
        if (TP_EVT_IS_SOFTWARE(e) || TP_EVT_CHANNEL(e) != ch) continue;
        uint32_t pol = TP_EVT_RISING(e), ts = TP_EVT_TIMESTAMP(e);
        if (pol == prev_pol) return TP_WAVE_LOST;
        prev_pol = pol;
        if (!pol) { last_fall = ts; continue; }
        if (have_rise) {
            uint32_t p = tp_ts_diff(ts, last_rise);
            w->period_sum += p;
            w->high_sum   += tp_ts_diff(last_fall, last_rise);
            if (p < w->period_min) w->period_min = p;
            if (p > w->period_max) w->period_max = p;
            w->periods++;
        }
        last_rise = ts;
        have_rise = 1;
    }
    return w->periods == n ? TP_WAVE_OK : TP_WAVE_SHORT;
}

// Measure `n` full periods of the wave on input pin `ch`, using `buf`
// (TP_WAVE_WORDS(n) words) as scratch. Frequency is n * clock / period_sum,
// duty cycle high_sum / period_sum, and min / max give the period jitter.
// Every edge is timestamped by hardware, so the answer does not depend on
// how fast the code runs, only on the capture loop keeping up.
static inline int tp_measure_wave(uint32_t ch, uint32_t n, uint32_t timeout,
                                  uint32_t *buf, tp_wave_t *w) {
    int r = tp_capture_edges(ch, buf, TP_WAVE_WORDS(n), timeout);
    if (r != TP_WAVE_OK) {
        w->periods = 0; w->period_sum = 0; w->high_sum = 0;
        w->period_min = 0xFFFFFFFFu; w->period_max = 0;
        return r;
    }
    return tp_wave_from_edges(ch, buf, TP_WAVE_WORDS(n), n, w);
}

#endif // TP_APPS_H
