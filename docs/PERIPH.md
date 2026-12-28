# Watchdog, pulse-width modulation (PWM) and SPI master

Three peripherals for the general builds: a watchdog that resets the chip
when software stops kicking it, two pulse-width modulation (PWM) channels
with 16-bit period and duty that can take the place of any output pin's
built-in function, and a serial peripheral interface (SPI) master in
hardware, 8 bits per transfer in all four SPI modes, up to 25 MHz.

**Where they exist.** Only in builds compiled with `TIQORA_PERIPH_PLUS`
defined, like the central, graphics and tensor processing unit (CPU / GPU /
TPU) modes ([MODES.md](MODES.md)) are only in
builds with `TIQORA_MODES`. They are not in the Tiny Tapeout tile. With the
define off the tile's gate netlist is byte-for-byte the v31-modes netlist:
`bash syn/tile_identity.sh v31-modes` reports `TILE NETLIST IDENTICAL`
(6,090 cells), and with `-DTIQORA_PERIPH_PLUS` as its third argument it
reports `CHANGED` (7,613 cells) (measured, v33-periph-target with the SPI
master, 2026-12-23, Yosys 0.33).
The tape-out target that builds them is `sky130-macro-periph`
([targets/README.md](../targets/README.md)): the plain-pin sky130 macro
with the define, run at gate level in lockstep with the RTL on a watchdog,
PWM and SPI program (G7). It is hardened and signed off: 420 × 420 µm at
25 ns, 55/55 signoff gates (worst setup slack +7.515 ns at max_ss_100C_1v60,
worst hold slack +0.086 ns at min_ff_n40C_1v95, DRC, LVS and antenna 0,
placed utilisation 67.0%) and G7 with 6/6 netlist mutants caught, all with
the capture glitch filter, the UART receive queue and periodic deadlines
(measured, LibreLane 3.0.14, GitHub targets run 52102080641 on v39-period,
2026-12-27; +6.042 ns and 63.2% without periodic deadlines, targets run
52079726827 on v37-uartfifo; +6.655 ns and
62.2% with the filter alone, targets run 51986057928; +6.649 ns and 60.9%
with neither, targets run 51706009406 at v34-timing b495d97; before the resizer setup margins were raised it was +4.101 ns,
targets run 51469587577 at b3068f5).

The RTL (register-transfer level source) is one module per block, beside the existing peripherals:

| File | What it is |
|---|---|
| `src/periph/tp_wdog.sv` | the watchdog: timeout counter, key check, sticky enable, the reset it requests |
| `src/periph/tp_pwm.sv` | both PWM channels, their shared prescaler and the pin routing |
| `src/periph/tp_spi.sv` | the SPI master: clock divider, mode, shift register, pin routing |
| `src/periph/tp_periph.sv` | decodes the new registers (under `ifdef TIQORA_PERIPH_PLUS`); a PWM channel wins a pin over SCK or MOSI |
| `src/tp_soc.sv` | ORs the watchdog's reset into every block but the pin straps; puts a routed channel, SCK or MOSI in place of a pin's function |
| `sw/tp_periph_plus.h` | the C interface: `tp_wdog_*`, `tp_pwm_*` and `tp_spi_*` |

## Registers

Offsets from `0x3000_0000`, after the general-purpose input/output (GPIO) and
universal asynchronous receiver-transmitter (UART) registers. Every existing
register keeps its offset and reset value. Without the define these offsets
read 0 and ignore stores. With `0x38` and `0x3C` the peripheral block's
sixteen word offsets are all used.

| Offset | Name | Access | Bits | Reset |
|---|---|---|---|---|
| `0x24` | `WDOG_CTRL` | RW | 0 `EN`: write 1 to start; only a reset clears it. 1 `FIRED`: the last reset came from the watchdog; write 1 to clear. 7:4 `TO`: timeout 2^(11+TO) clocks, writable only while `EN` is 0 | `0x000000F0` |
| `0x28` | `WDOG_KICK` | W | `0xA5` in bits 7:0 restarts the timeout; any other value while `EN` is 1 resets the chip at once. Reads 0 | — |
| `0x2C` | `PWM_CTRL` | RW | 0 `EN0`, 1 `EN1`; 6:4 `PRE`, a tick is 2^PRE clocks; 10:8 `PIN0`, 11 `ROUTE0`; 14:12 `PIN1`, 15 `ROUTE1` | `0` |
| `0x30` | `PWM0` | RW | 15:0 `TOP`, 31:16 `DUTY` of channel 0 (reads what was written) | `0` |
| `0x34` | `PWM1` | RW | the same for channel 1 | `0` |
| `0x38` | `SPI_CTRL` | RW | 7:0 `DIV`: SCK half period DIV+1 clocks; 8 `CPOL`; 9 `CPHA`; 10 `EN`: SCK and MOSI on the pins; 14:12 `SCK_PIN`; 18:16 `MOSI_PIN` (`uo_out`); 22:20 `MISO_PIN` (`ui_in`); 31 `BUSY` (read only). Stores while `BUSY` are ignored | `0x00000003` |
| `0x3C` | `SPI_DATA` | RW | write: bits 7:0 start a transfer (ignored while `BUSY`); read: 7:0 the byte received by the last transfer, 31 `BUSY` | `0` |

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

The watchdog case of `make periph`, drawn from that simulation
(`docs/tools/wdog_wave.py`; the target fails if the trace and
`docs/images/wdog_trace.txt` ever differ). Eight kicks at growing gaps keep
it off, a store of 0 to `WDOG_CTRL` does not stop it, and once the kicks
stop the chip resets 8,194 clocks after the last one (TO 2 is 8,192;
measured). After the restart a wrong key resets it one clock after the
store:

![Watchdog](images/wdog_wave.svg)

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

The directed cases of `make periph`, drawn from the pins of that simulation
(`docs/tools/pwm_wave.py`; the target fails if the pins and
`docs/images/pwm_trace.txt` ever differ). A store in mid-period changes
nothing until the period ends:

![PWM channels](images/pwm_wave.svg)

## SPI master

- **A transfer** is 8 bits, most significant first, in 16 half periods of
  `DIV`+1 clocks: f_SCK = f_clk / (2 (`DIV`+1)), 25 MHz (`DIV` 0) down to
  98 kHz (`DIV` 255) at 50 MHz. The reset value, `DIV` 3, is 6.25 MHz. It
  starts the clock after the store to `SPI_DATA`; `BUSY` stays 1 until the
  sixteenth half period has ended. Software polls `BUSY` (in `SPI_CTRL` or
  `SPI_DATA`), as it does the UART's.
- **All four SPI modes.** SCK idles at `CPOL`; in half period p of a
  transfer it is p[0] ^ `CPOL` ^ `CPHA`, which is the mode table: with
  `CPHA` 0 the first edge falls in the middle of bit 7, with `CPHA` 1 at
  its start. MOSI shows bit 7 from the first half period and moves to the
  next bit at the start of every even half period, the edges on which a
  slave shifts in either mode; it is low between transfers. SCK and MOSI
  are registered: each changes only on a clock edge.
- **MISO** comes from `ui_in[MISO_PIN]` through the capture unit's two-flop
  synchroniser, the same levels `GPIO_IN` reads, so the SPI block pays for
  no synchroniser of its own. It is read at the end of each odd half
  period, that is the pin as it was 2 clocks before the slave's next shift
  edge. A slave whose output settles within 2 (`DIV`+1) - 2 clocks of its
  shift edge reads correctly: any `DIV` >= 1 (12.5 MHz and below) with a
  slave output delay under 40 ns at 50 MHz. `DIV` 0 is for writing only
  (displays, DACs): its reads are what the pin showed a clock too early.
- **Locked while busy.** A store to `SPI_CTRL` or `SPI_DATA` during a
  transfer is ignored, so a transfer always runs in the mode and at the
  rate it started with.
- **Pins.** `EN` = 1 shows SCK on `uo_out[SCK_PIN]` and MOSI on
  `uo_out[MOSI_PIN]` in place of those pins' built-in functions, where
  `GPIO_SEL` selects the function, as for a PWM channel; a GPIO pin is never
  touched. A PWM channel routed to the same pin wins; SCK wins over MOSI.
  The chip select is any GPIO pin, driven by software around the transfers
  (one store each with `GPIO_CLR` / `GPIO_SET`). At reset nothing is
  routed, so the power-up pins are unchanged (the `reset_pins` proof covers
  this build).
- **Against the software SPI.** `sw/tp_spi.h` bit-bangs mode 0 on GPIO pins
  at about 100 kHz (its own documented figure); this block runs a byte in
  16 (`DIV`+1) clocks, 32 clocks (0.64 µs) at `DIV` 1, plus the few
  instructions of `tp_spi_transfer()`.

```c
#include "tp_periph_plus.h"
tp_spi_begin(1, 0, 2, 3, 6);   // 12.5 MHz, mode 0; SCK uo_out[2], MOSI uo_out[3], MISO ui_in[6]
GPIO_CLR = 1u << 6;            // chip select (uo_out[6], a GPIO pin) low
uint8_t id = tp_spi_transfer(0x9F);
GPIO_SET = 1u << 6;
```

The first byte of the four mode frames of `make periph`, drawn from the
pins of that simulation (`docs/tools/spi_wave.py`; the target fails if the
pins and `docs/images/spi_trace.txt` ever differ):

![SPI master, four modes](images/spi_wave.svg)

## UART receive queue

In every general build (`TIQORA_PERIPH_PLUS` or `TIQORA_MODES`) the UART
receiver keeps up to four bytes, first in, first out (`src/periph/tp_periph.sv`,
docs/ROADMAP.md rank 5). The Tiny Tapeout tile keeps its one-byte receiver,
and `syn/tile_identity.sh` shows its netlist is unchanged.

| register | tile | general builds |
|---|---|---|
| `UART_DATA` read | the last byte received | the oldest byte waiting; the read takes it off the queue |
| `UART_STAT` bit 1 `RX_VALID` | a byte is waiting | at least one byte is waiting |
| `UART_STAT` bit 2 `RX_OVERRUN` | a second byte replaced an unread one | a byte landed while four were waiting and was dropped; the four kept bytes are intact |
| `UART_STAT` bits 5:3 `RX_LEVEL` | 0 | bytes waiting, 0 to 4 (`uart_rx_level()` in `sw/tp_io.h`) |

Reading `UART_DATA` clears `RX_OVERRUN`. A read in the same clock as a
landing byte frees the slot the byte takes, so a full queue that is read
in time loses nothing. At 115,200 baud four bytes are 347 µs, so a host can
send a short command while the processor sleeps in `TWAIT`.

The queue sits after the unchanged `tp_uart` receiver, which hands each
byte over in the clock after it lands. `make uartq` checks the tile and
both general builds (`test/tb_uartq.sv`), and 6 audit mutants in
`test/audit_mutants.py` are all caught. In layout it costs 69 standard
cells and 1,608 µm² in the peripherals macro (12,691 to 12,760 cells,
101,007 to 102,615 µm², LibreLane metrics, buffers included; measured,
targets run 51986057928 against 52079726827), and both macros still sign
off 55/55 with G7.

![UART receive queue](images/uart_queue.svg)

## Cost

| | Cells | Flip-flops | Cell area | Source |
|---|---|---|---|---|
| `tp_wdog` alone | 199 | 37 | 1,688 µm² | measured (v32-periph, 2026-12-23, Yosys 0.33, sky130_fd_sc_hd tt_025C_1v80, `bash syn/periph_area.sh`) |
| `tp_pwm` alone | 845 | 182 | 7,589 µm² | same |
| `tp_spi` alone | 285 | 43 | 2,246 µm² | measured (v33-periph-target, 2026-12-23, Yosys 0.33, sky130_fd_sc_hd tt_025C_1v80, `bash syn/periph_area.sh`) |
| Tiny Tapeout top, define off | 6,090 | 1,225 | 52,414 µm², 45.6% of the 3x2 tile | same (`bash syn/area_sky130.sh`) |
| Tiny Tapeout top, define on, watchdog and PWM only | 7,260 | 1,445 | 62,076 µm², 54.0% of the 3x2 tile (+18.4%) | measured (v32-periph, before the SPI master, `PLUS=1 bash syn/area_sky130.sh`) |
| Tiny Tapeout top, define on, with the SPI master | 7,613 | 1,488 | 64,537 µm², 56.2% of the 3x2 tile (+23.1%) | measured (v33-periph-target, `PLUS=1 bash syn/area_sky130.sh`) |
| with the modes too | 10,285 | 1,522 | 83,185 µm² (modes alone: 70,902) | measured (v33-periph-target, `MODES=1 PLUS=1 bash syn/area_sky130.sh`) |
| the `sky130-macro-periph` macro (all three) | 9,615 | 1,488 | 67,614 µm², 38.3% of its 420 × 420 µm die | measured (v33-periph-target, Yosys 0.33, `python3 syn/targets/tapeout.py synth sky130-macro-periph`; LibreLane's synthesis adds the Tiny Tapeout drive buffers) |
| the same macro placed and routed | 13,691 standard cells (LibreLane metric `design__instance__count__stdcell`) | — | 108,761 µm² of standard cells (LibreLane metric `design__instance__area__stdcell`), 67.0% placed utilisation | measured (LibreLane 3.0.14, targets run 52102080641, v39-period 0aa20fb, with the filter, the UART queue and periodic deadlines; 12,760 cells, 102,615 µm², 63.2% in targets run 51706009406, v34-timing b495d97; 102,874 µm² and 63.3% at b3068f5, run 51469587577) |

Most of the PWM area is its 162 flip-flops of period, duty, shadow and
counter. The SPI master is 2,246 µm² against the roadmap prototype's
1,599 µm² (mode 0 only, no pin routing, no read-back; `syn/roadmap/spi_proto.sv`):
the difference is the four modes, the pin multiplexers and the locked
control register. **Why not in the tile:** the hardened 3x2 tile places at 72% core
utilisation (README, GitHub run 50600021640); 18.4% more cells would put it
near 85% (estimate, assuming the placed overhead scales with cell area), well
above the 60–70% at which Tiny Tapeout designs route reliably. An 8-bit PWM
measures 4,325 µm² alone ([ROADMAP.md](ROADMAP.md)), still too much for the
tile's margin on its own.

## Verification

| Check | What it shows |
|---|---|
| `make -C test periph` | `sw/examples/periph_e2e.c` from flash through the real pins: directed PWM cases (mid-period updates, duty 0 and full, a shared pin, a pin back to GPIO, prescaler 8, a channel off and on, a one-tick period, the full 16-bit period) and 40 random steps from `sw/mkperiph.py SEED`; then the SPI master against an SPI slave played by the bench, two bytes in each of the four modes at `DIV` 1, mode 3 at `DIV` 7 and mode 0 at `DIV` 0, both registers locked during a transfer, a PWM channel winning the SCK pin, SCK winning a pin MOSI also names; then the watchdog started, locked, kicked eight times in time, starved, and fed a wrong key. `sw/periph_model.py` replays every store and every input pin and must predict every GPIO, PWM and SPI pin on every clock, every load from the new registers and the edge of both resets; the bench checks the transcript across the three boots (each byte the master read), the bytes the slave received, the 15 held clocks, pins and chip selects while held, and that the chip boots from flash though BOOT is high by then |
| `syn/formal/run.sh` | `tp_wdog`: sticky `EN` and frozen `TO`; the reset rises exactly when the clocks since the last kick reach 2^(11+TO) or a wrong key arrives, never otherwise; held for exactly 15 clocks. `tp_pwm`: period and duty change only at a period's end; the counter never passes `TOP`; the output is the compare; nothing is routed at reset. `tp_spi`: divider, mode and pins frozen during a transfer, which starts only from a store while idle; SCK is p[0] ^ CPOL ^ CPHA and changes only at the end of a half period, CPOL between transfers; a transfer ends only after its sixteenth half period; MOSI is bit 7 - p/2 of the byte stored; the bit shifted in is the synchronised MISO of that clock; pins only with `EN`, SCK over MOSI. And the whole chip's reset pins with the define on. Bounded from reset, then k-induction (z3) |
| `syn/formal/mutants.py`, `test/audit_mutants.py` | each of those checks fails on deliberate breaks of the RTL (counts in [VPLAN.md](VPLAN.md)) |
| `make -C test lint` | Verilator `-Wall` clean with the define on (`periph-lint`) |
