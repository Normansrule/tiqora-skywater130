// periph_e2e.c — the watchdog and the PWM channels (TIQORA_PERIPH_PLUS) from C.
//
// Run from flash by test/tb_periph.sv (make -C test periph). The bench
// records every store to the peripheral registers and every change on
// uo_out; sw/periph_model.py replays the stores and must predict every pin
// the program drives, clock by clock, and every watchdog reset.
//
// The program boots three times; RAM (outside the chip) carries the stage:
//   boot 1  PWM: directed cases, then the random steps of periph_rand.h
//           (sw/mkperiph.py SEED). Watchdog: start with TO 2 (8,192 clocks),
//           check EN and TO are locked, kick it in time eight times, then
//           stop kicking. It bites; the chip restarts from flash.
//   boot 2  FIRED is set, EN clear, TO back at 15. Clear FIRED, start it
//           again and kick with a wrong key: it bites at once.
//   boot 3  FIRED again; clear it and say done.
// The transcript, one line each (the bench checks every one):
//   ready 000000f0  pwm  rb Y  rand  wdog  lock Y  kicked  starve
//   ready 000000f2  bite 1  clr 000000f0  badkey
//   ready 000000f2  bite 2  done
#include <stdint.h>
#include "../tiqora.h"
#include "../tp_io.h"
#include "../tp_periph_plus.h"
#include "periph_rand.h"

#define STAGE (*(volatile uint32_t *)0x100F0000u)   // RAM A, far above .bss

static void wait_clocks(uint32_t n) { tp_wait(tp_time() + n); }
static void yn(const char *what, int ok) { uart_puts(what); uart_puts(ok ? " Y\n" : " N\n"); }
static void say_hex(const char *what, uint32_t v) { uart_puts(what); uart_putc(' '); uart_puthex(v); uart_putc('\n'); }

static void pwm_directed(void) {
    GPIO_OUT = 0x00;
    GPIO_SEL = PIN_UART_TX | (1u << 0) | (1u << 1);
    // 1. two channels on pins 0 and 1
    tp_pwm_set(0, 9, 3);
    tp_pwm_set(1, 4, 4);
    PWM_CTRL = (0x8u | 0u) << 8 | (0x8u | 1u) << 12 | 3u;
    wait_clocks(200);
    yn("rb", PWM_CTRL == 0x9803u && PWM0 == 0x00030009u && PWM1 == 0x00040004u);
    // 2. new values mid-period: they wait for the period to end
    tp_pwm_set(0, 9, 7);
    wait_clocks(100);
    tp_pwm_set(0, 2, 1);
    wait_clocks(100);
    // 3. always low, always high
    tp_pwm_set(0, 7, 0);
    tp_pwm_set(1, 7, 100);
    wait_clocks(100);
    // 4. both channels on pin 2: channel 0 wins
    tp_pwm_set(0, 5, 2);
    PWM_CTRL = (0x8u | 2u) << 8 | (0x8u | 2u) << 12 | 3u;
    GPIO_SEL = PIN_UART_TX | (1u << 2);
    wait_clocks(100);
    // 5. the pin back to GPIO: GPIO_OUT shows, the channel does not
    GPIO_OUT = 0x04;
    pins_use_gpio(1u << 2);
    wait_clocks(50);
    // 6. a tick of 8 clocks
    tp_pwm_route(0, 0);
    tp_pwm_route(1, 1);
    tp_pwm_prescale(3);
    wait_clocks(600);
    // 7. channel 1 off and on again
    tp_pwm_enable(1, 0);
    wait_clocks(60);
    tp_pwm_enable(1, 1);
    wait_clocks(100);
    // 8. a period of one tick
    tp_pwm_prescale(0);
    tp_pwm_set(0, 0, 0);
    tp_pwm_set(1, 0, 1);
    wait_clocks(80);
    // 9. the full 16 bits: high for 65,535 clocks, low for one
    tp_pwm_set(0, 0xFFFFu, 0xFFFFu);
    tp_pwm_enable(1, 0);
    wait_clocks(66000);
    PWM_CTRL = 0;
}

static void pwm_random(void) {
    for (uint32_t i = 0; i < PERIPH_RAND_STEPS; i++) {
        const struct periph_step *s = &periph_rand[i];
        PWM0 = s->pwm0;
        PWM1 = s->pwm1;
        PWM_CTRL = s->ctrl;
        GPIO_OUT = s->gpio;
        GPIO_SEL = s->sel;
        wait_clocks(s->wait);
    }
}

int main(void) {
    UART_DIV = BAUD_DIV;
    uint32_t w = WDOG_CTRL;
    if (!(w & TP_WDOG_FIRED)) STAGE = 0;     // power-up: the RAM holds anything
    say_hex("ready", w);

    if (STAGE == 0) {
        uart_puts("pwm\n");
        pwm_directed();
        uart_puts("rand\n");
        pwm_random();
        uart_puts("wdog\n");
        tp_wdog_start(2);
        WDOG_CTRL = 0u;                      // neither stops it nor changes TO
        yn("lock", WDOG_CTRL == 0x21u);
        for (uint32_t i = 0; i < 8; i++) {
            wait_clocks(2000u + 500u * i);   // up to 5,500 of the 8,192 clocks
            tp_wdog_kick();
        }
        uart_puts("kicked\n");
        uart_puts("starve\n");
        uart_flush();
        // a pattern on the pins and a channel running, both for the bite to clear
        tp_pwm_set(0, 6, 3);
        PWM_CTRL = (0x8u | 0u) << 8 | 1u;
        GPIO_OUT = 0xA5;
        GPIO_SEL = PIN_UART_TX | (1u << 0);
        STAGE = 1;
        for (;;) { }
    }
    if (STAGE == 1) {
        uart_puts("bite 1\n");
        tp_wdog_clear_fired();
        say_hex("clr", WDOG_CTRL);
        STAGE = 2;
        uart_puts("badkey\n");
        uart_flush();
        tp_wdog_start(15);
        WDOG_KICK = 0x5Au;                   // not the key
        for (;;) { }
    }
    uart_puts("bite 2\n");
    tp_wdog_clear_fired();
    uart_puts("done\n");
    return 0;
}
