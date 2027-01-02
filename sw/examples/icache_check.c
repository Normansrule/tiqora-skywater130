// icache_check.c — the instruction cache (src/bus/tp_icache.sv) never
// returns a stale or wrong word. Runs the same on every build: on the Tiny
// Tapeout tile, which has no cache, it checks the plain fetch path.
//
// Two tiny functions are written into PSRAM 32 bytes apart, so with 8
// one-word lines they share cache indexes and must be told apart by their
// tags. Then one is rewritten in place while it is cached; the store must
// invalidate the line, or the old instruction runs again. The rewrite is
// done by a routine that is itself in PSRAM, on the other cache lines: code
// run from flash between two calls would evict the function by itself and
// hide a missing invalidation (the audit mutant showed that).
//     cd test && make icache
#include <stdint.h>
#include "../tiqora.h"
#include "../tp_io.h"

typedef uint32_t (*fn_t)(void);

// in .bss, which is PSRAM; 64-byte aligned so stub B lands 8 words after A
static uint32_t code[16] __attribute__((aligned(64)));

static uint32_t li_a0(uint32_t k) { return (k << 20) | (10u << 7) | 0x13u; }   // addi a0, x0, k
#define RET 0x00008067u                                                     // jalr x0, 0(ra)

int main(void) {
    UART_DIV = BAUD_DIV;
    GPIO_SEL = 0x10;

    code[0] = li_a0(1); code[1] = RET;          // A: return 1
    code[8] = li_a0(2); code[9] = RET;          // B: return 2, same indexes as A
    fn_t a = (fn_t)(uintptr_t)&code[0];
    fn_t b = (fn_t)(uintptr_t)&code[8];

    uint32_t alias = 0;
    for (int i = 0; i < 4; i++) { alias += a(); alias += b(); }   // 4 * (1 + 2)

    uint32_t before = 0;
    for (int i = 0; i < 3; i++) before += a();                    // 3 * 1

    // R(0, word, &code[0]) on lines 2..6: call A (caching it), store `word`
    // over A's first instruction, call A again and return what it gives.
    code[2] = 0x00008313u;                      // addi t1, ra, 0
    code[3] = 0x000600E7u;                      // jalr ra, 0(a2)     A, now cached
    code[4] = 0x00B62023u;                      // sw   a1, 0(a2)     rewrite A
    code[5] = 0x000600E7u;                      // jalr ra, 0(a2)     A again
    code[6] = 0x00030067u;                      // jalr x0, 0(t1)     return
    typedef uint32_t (*r_t)(uint32_t, uint32_t, uint32_t *);
    r_t r = (r_t)(uintptr_t)&code[2];
    uint32_t after = r(0, li_a0(5), &code[0]);                    // must be 5

    uart_puts("icache: alias "); uart_putu(alias);
    uart_puts(" before "); uart_putu(before);
    uart_puts(" after "); uart_putu(after);
    uart_puts((alias == 12 && before == 3 && after == 5) ? " ok\n" : " WRONG\n");
    uart_flush();
    return 0;
}
