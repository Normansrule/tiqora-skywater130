# Watchdog and pulse-width modulation (PWM)

Two peripherals for the general builds: a watchdog that resets the chip when
software stops kicking it, and two pulse-width modulation (PWM) channels with
16-bit period and duty that can take the place of any output pin's built-in
function.

**Where they exist.** Only in builds compiled with `TIQORA_PERIPH_PLUS`
defined, like the central, graphics and tensor processing unit (CPU / GPU /
TPU) modes ([MODES.md](MODES.md)) are only in
builds with `TIQORA_MODES`. They are not in the Tiny Tapeout tile. With the
define off the tile's gate netlist is byte-for-byte the v31-modes netlist:
`bash syn/tile_identity.sh v31-modes` reports `TILE NETLIST IDENTICAL`
(6,090 cells), and with `-DTIQORA_PERIPH_PLUS` as its third argument it
reports `CHANGED` and exits 1 (measured, v32-periph, 2026-12-23, Yosys 0.33).
The tape-out target that builds them is `sky130-macro-periph`
([targets/README.md](../targets/README.md)): the plain-pin sky130 macro
with the define, run at gate level in lockstep with the RTL on a watchdog
and PWM program (G7).

The RTL (register-transfer level source) is one module per block, beside the existing peripherals:

| File | What it is |
|---|---|
| `src/periph/tp_wdog.sv` | the watchdog: timeout counter, key check, sticky enable, the reset it requests |
| `src/periph/tp_pwm.sv` | both PWM channels, their shared prescaler and the pin routing |
| `src/periph/tp_periph.sv` | decodes the new registers (under `ifdef TIQORA_PERIPH_PLUS`) |
| `src/tp_soc.sv` | ORs the watchdog's reset into every block but the pin straps; puts a routed channel in place of a pin's function |
| `sw/tp_periph_plus.h` | the C interface: `tp_wdog_*` and `tp_pwm_*` |

## Registers

Offsets from `0x3000_0000`, after the general-purpose input/output (GPIO) and
universal asynchronous receiver-transmitter (UART) registers. Every existing
register keeps its offset and reset value. Without the define these offsets
read 0 and ignore stores, as `0x38` and `0x3C` always do.

| Offset | Name | Access | Bits | Reset |
|---|---|---|---|---|
| `0x24` | `WDOG_CTRL` | RW | 0 `EN`: write 1 to start; only a reset clears it. 1 `FIRED`: the last reset came from the watchdog; write 1 to clear. 7:4 `TO`: timeout 2^(11+TO) clocks, writable only while `EN` is 0 | `0x000000F0` |
| `0x28` | `WDOG_KICK` | W | `0xA5` in bits 7:0 restarts the timeout; any other value while `EN` is 1 resets the chip at once. Reads 0 | — |
| `0x2C` | `PWM_CTRL` | RW | 0 `EN0`, 1 `EN1`; 6:4 `PRE`, a tick is 2^PRE clocks; 10:8 `PIN0`, 11 `ROUTE0`; 14:12 `PIN1`, 15 `ROUTE1` | `0` |
| `0x30` | `PWM0` | RW | 15:0 `TOP`, 31:16 `DUTY` of channel 0 (reads what was written) | `0` |
| `0x34` | `PWM1` | RW | the same for channel 1 | `0` |

## Watchdog

- **Off at reset.** Writing `EN` = 1 starts the count from 0 with the `TO`
  written in the same store. From then on nothing but a reset clears `EN` or
  changes `TO`, so code that has run away cannot stop the watchdog or
  lengthen its timeout.
- **Counts core clocks, not timing-unit ticks.** Software moves the timebase
  on purpose (`TADJ` steps it, `TRATE` trims its rate), so a watchdog on
  ticks could be held off by the very code it watches. `TO` 0 is 2,048 clocks
  (41 µs at 50 MHz); `TO` 15 is 2^26 clocks (1.34 s).
- **It resets the chip, rather than raising a flag on a pin.** A flag needs
  something outside the chip to act on it; most boards have nothing there.
  The reset is held for 15 clocks and reaches everything the external reset
  does (core, bus, quad serial peripheral interface (QSPI) memory controller, timing unit, GPIO, UART, PWM) with two
  exceptions:
  - the **pin straps**. The boot source (`ui[7]`) and the QSPI read latency
    (`ui[2:0]`) keep what they latched at the last external reset, because by
    the time the watchdog fires those pins are the application's inputs (all
    eight are capture channels). The chip restarts the way it powered up.
  - the **watchdog itself**, so `FIRED` survives and the restarted program
    can tell why it restarted. The watchdog returns to off with `TO` 15.

  The QSPI wake-up that follows is the one every reset runs; it is safe from
  any memory state (`make wake`, `make reset`). The bidirectional pins stay
  driven by the controller, which raises both chip selects in reset; only the
  external reset releases them for the demo board's programmer.

From C:

```c
#include "tp_periph_plus.h"
if (tp_wdog_fired()) { /* the last reset was the watchdog's */ tp_wdog_clear_fired(); }
tp_wdog_start(10);          // 2^21 clocks = 42 ms at 50 MHz
for (;;) { do_work(); tp_wdog_kick(); }
```

## PWM

- A period is `TOP`+1 ticks; the output is high for the first `DUTY` ticks of
  each period (`DUTY` 0: always low; `DUTY` > `TOP`: always high). The
  frequency is f_clk / 2^PRE / (`TOP`+1): 763 Hz to 25 MHz at 50 MHz with
  `PRE` 0, down to 6 Hz with `PRE` 7.
- **Glitch-free update.** A store to `PWMn` lands in a shadow register and
  the channel takes it at the end of the current period, so no period is cut
  short or doubled. While a channel is off it takes new values at once.
- The output is registered, one clock behind its counter. The prescaler is
  shared and starts from 0 when the first channel turns on.
- **Pins.** `ROUTEn` = 1 shows channel n on `uo_out[PINn]` in place of that
  pin's built-in function, where `GPIO_SEL` selects the function; a GPIO pin
  is never touched. Channel 0 wins a pin both name. At reset nothing is
  routed, so the power-up pins are as on a chip without PWM: `uo_out` 0x10,
  `uio_out` 0xC1, `uio_oe` 0x00, proved from any state for this build too
  (`reset_pins -DTIQORA_PERIPH_PLUS` in `syn/formal/run.sh`).

```c
tp_pwm_set(0, 999, 250);    // 1,000 ticks, 25% high
tp_pwm_route(0, 1);         // on uo_out[1] instead of TRIG1
tp_pwm_enable(0, 1);
```

## Cost

| | Cells | Flip-flops | Cell area | Source |
|---|---|---|---|---|
| `tp_wdog` alone | 199 | 37 | 1,688 µm² | measured (v32-periph, 2026-12-23, Yosys 0.33, sky130_fd_sc_hd tt_025C_1v80, `bash syn/periph_area.sh`) |
| `tp_pwm` alone | 845 | 182 | 7,589 µm² | same |
| Tiny Tapeout top, define off | 6,090 | 1,225 | 52,414 µm², 45.6% of the 3x2 tile | same (`bash syn/area_sky130.sh`) |
| Tiny Tapeout top, define on | 7,260 | 1,445 | 62,076 µm², 54.0% of the 3x2 tile (+18.4%) | same (`PLUS=1 bash syn/area_sky130.sh`) |
| with the modes too | 9,816 | 1,479 | 80,151 µm² (modes alone: 70,902) | same (`MODES=1 PLUS=1 bash syn/area_sky130.sh`) |

Most of the PWM area is its 162 flip-flops of period, duty, shadow and
counter. **Why not in the tile:** the hardened 3x2 tile places at 72% core
utilisation (README, GitHub run 50600021640); 18.4% more cells would put it
near 85% (estimate, assuming the placed overhead scales with cell area), well
above the 60–70% at which Tiny Tapeout designs route reliably. An 8-bit PWM
measures 4,325 µm² alone ([ROADMAP.md](ROADMAP.md)), still too much for the
tile's margin on its own.

## Verification

| Check | What it shows |
|---|---|
| `make -C test periph` | `sw/examples/periph_e2e.c` from flash through the real pins: directed PWM cases (mid-period updates, duty 0 and full, a shared pin, a pin back to GPIO, prescaler 8, a channel off and on, a one-tick period, the full 16-bit period) and 40 random steps from `sw/mkperiph.py SEED`; then the watchdog started, locked, kicked eight times in time, starved, and fed a wrong key. `sw/periph_model.py` replays every store and must predict every GPIO and PWM pin on every clock and the edge of both resets; the bench checks the transcript across the three boots, the 15 held clocks, pins and chip selects while held, and that the chip boots from flash though BOOT is high by then |
| `syn/formal/run.sh` | `tp_wdog`: sticky `EN` and frozen `TO`; the reset rises exactly when the clocks since the last kick reach 2^(11+TO) or a wrong key arrives, never otherwise; held for exactly 15 clocks. `tp_pwm`: period and duty change only at a period's end; the counter never passes `TOP`; the output is the compare; nothing is routed at reset. And the whole chip's reset pins with the define on. Bounded from reset, then k-induction (z3) |
| `syn/formal/mutants.py`, `test/audit_mutants.py` | each of those checks fails on deliberate breaks of the RTL (counts in [VPLAN.md](VPLAN.md)) |
| `make -C test lint` | Verilator `-Wall` clean with the define on (`periph-lint`) |
