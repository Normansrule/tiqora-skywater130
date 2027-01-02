// periph_e2e.c — the watchdog, the PWM channels and the SPI master
// (TIQORA_PERIPH_PLUS) from C.
//
// Run from flash by test/tb_periph.sv (make -C test periph). The bench
// records every store to the peripheral registers and every change on
// uo_out; sw/periph_model.py replays the stores and must predict every pin
// the program drives, clock by clock, every load from the new registers and
// every watchdog reset. The bench also plays an SPI slave on the pins.
//
// The program boots three times; RAM (outside the chip) carries the stage:
//   boot 1  PWM: directed cases, then the random steps of periph_rand.h
//           (sw/mkperiph.py SEED). SPI: SCK on uo_out[2], MOSI on uo_out[3],
//           MISO from ui_in[6], chip select uo_out[6] as GPIO; two bytes
//           in each of the four modes at divider 1, then mode 3 at
//           divider 7 and mode 0 at divider 0 (25 MHz, the read not
//           checked here), SPI_CTRL and SPI_DATA locked during a
//           transfer, a PWM channel winning the SCK pin, SCK winning a pin
//           MOSI also names, and SPI turned off. Watchdog: start with TO 2 (8,192 clocks),
//           check EN and TO are locked, kick it in time eight times, then
//           stop kicking. It bites; the chip restarts from flash.
//   boot 2  FIRED is set, EN clear, TO back at 15. Clear FIRED, start it
//           again and kick with a wrong key: it bites at once.
//   boot 3  FIRED again; clear it and say done.
// The transcript, one line each (the bench checks every one):
//   ready 000000f0  pwm  rb Y  rand  spi  x 0000rrss (six lines)  slock Y
//   spi done  wdog  lock Y  kicked  starve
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

// SPI: the bench's slave answers 0x3C + n to the first byte of frame n
// and the complement of that first byte to the second.
#define SPI_FRAMES 6u
static uint8_t spi_b1(uint32_t k) { return (uint8_t)(0x5Au + 0x13u * k); }
static uint8_t spi_b2(uint32_t k) { return (uint8_t)(0xA5u ^ (0x21u * k)); }
static const uint8_t spi_mode[SPI_FRAMES] = {0, 1, 2, 3, 3, 0};
static const uint8_t spi_div[SPI_FRAMES]  = {1, 1, 1, 1, 7, 0};

static void spi_test(void) {
    PWM_CTRL = 0;                                  // no channel left on a pin
    GPIO_OUT = 1u << 6;                            // chip select high (idle)
    GPIO_SEL = PIN_UART_TX;
    for (uint32_t k = 0; k < SPI_FRAMES; k++) {
        tp_spi_begin(spi_div[k], spi_mode[k], 2, 3, 6);
        wait_clocks(40);                           // the slave sees SCK idle
        GPIO_CLR = 1u << 6;
        uint32_t r1 = tp_spi_transfer(spi_b1(k));
        uint32_t r2 = tp_spi_transfer(spi_b2(k));
        GPIO_SET = 1u << 6;
        say_hex("x", (r1 << 8) | r2);
    }
    // a store to SPI_CTRL during a transfer is ignored
    tp_spi_begin(20, 0, 2, 3, 6);
    uint32_t before = SPI_CTRL;
    SPI_DATA = 0x00;
    SPI_CTRL = 0x00007700u;
    uint32_t during = SPI_CTRL;
    while (tp_spi_busy()) { }
    yn("slock", during == (before | TP_SPI_BUSY) && SPI_CTRL == before);
    // a store to SPI_DATA during a transfer is ignored (the pins show 0x0F)
    tp_spi_begin(5, 1, 2, 3, 6);
    SPI_DATA = 0x0F;
    SPI_DATA = 0xF0;
    while (tp_spi_busy()) { }
    // a PWM channel routed to SCK's pin wins it; then SPI off
    tp_pwm_set(0, 3, 2);
    PWM_CTRL = (0x8u | 2u) << 8 | 1u;
    SPI_DATA = 0x81;
    wait_clocks(400);
    PWM_CTRL = 0;
    // SCK and MOSI named on one pin: SCK wins it
    tp_spi_begin(1, 0, 2, 2, 6);
    SPI_DATA = 0xFF;
    wait_clocks(100);
    tp_spi_end();
    // without EN a transfer runs on no pin: SCK (idling high) and MOSI named
    // on UART TX's pin must leave the serial line alone
    SPI_CTRL = 4u << 12 | 4u << 16 | 1u << 8 | 1u;
    SPI_DATA = 0x7E;
    wait_clocks(300);
    uart_puts("spi done\n");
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
        uart_puts("spi\n");
        spi_test();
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
