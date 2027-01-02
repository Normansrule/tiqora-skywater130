# Roadmap: what to build next

A ranked list of features for Tiqora (this repository) and Tiqora-Serial
(Normansrule/tinytapeout-tiqora, the 1x2 tile driven over its universal asynchronous receiver-transmitter
(UART), with no
processor), each with what a user gains and what it costs in silicon. Every
number is labelled: **measured** (with the version and the command that gives
it) or **estimate** (with what it is estimated from).

Costs come from `python3 syn/roadmap/roadmap_area.py LIB SERIAL_TREE`, which
synthesises small prototypes onto sky130_fd_sc_hd with the same flow as
`syn/area_sky130.sh` (Yosys 0.33, the tt_025C_1v80 library, the cells the flow
excludes marked dont_use). Measured on v32-periph (2026-12-23) and on
Tiqora-Serial v31-modes 38a8f3f, whose `src/sync` is byte-identical to this
repository's. The prototypes are cost models only: none is simulated or
built into the chip. Cell area is before place and route.

The starting points (measured, same command): the Tiqora tile is
52,414 µm² of cells, 45.6% of its 3x2 tile, and places at 72% core
utilisation (README, GitHub run 50600021640); Tiqora-Serial is 21,718 µm²
and signs off at 84.6% utilisation on its 1x2 tile, after its LATE flag was
already left out because the tile did not route with it.

## Just done: watchdog, PWM and the SPI master

The watchdog and the two pulse-width modulation (PWM) channels of
[PERIPH.md](PERIPH.md) cost 1,688 µm² and 7,589 µm² alone, +9,662 µm² (+18.4%)
on the Tiny Tapeout top (measured, v32-periph, `bash syn/periph_area.sh`).
The hardware SPI master (rank 3 below) costs 2,246 µm² alone; with all
three the top is 64,537 µm², +12,123 µm² (+23.1%) (measured,
v33-periph-target, 2026-12-23, Yosys 0.33, `bash syn/periph_area.sh`).
They are in the general builds behind `TIQORA_PERIPH_PLUS`, not in the
tile, and the `sky130-macro-periph` tape-out target hardens them and signs
off 55/55 with G7 (rank 2, GitHub targets run 51469587577; again in
run 51706009406 on v34-timing with +6.649 ns setup slack).

## Ranked

| Rank | Feature | Exists? | User gain | Cost on Tiqora | Cost on Tiqora-Serial | Recommendation |
|---|---|---|---|---|---|---|
| 1 | **Capture glitch filter on** (`FILTW` = 2: an edge counts after 3 equal samples) | **done** (v36-filter): `src/tp_soc.sv` sets `FILTW` = 2 when `TIQORA_MODES` or `TIQORA_PERIPH_PLUS` is defined, so the modes and peripherals builds (and their sky130 macros and the Basys 3 build) filter; the tile keeps 0, netlist identical (`syn/tile_identity.sh`). GPIO input, the UART receiver and SPI MISO keep their own unfiltered two-flop synchronizer in those builds, so only edge capture is filtered. `make filter` checks all three builds (4 audit mutants caught). Both macros re-hardened with it on, 55/55 and G7 pass: modes setup +6.250 ns max_ss (was +4.837), peripherals +6.655 ns (was +6.649), utilisation 58.2% and 62.2% (measured, GitHub targets run 51986057928) | rejects pulses shorter than 3 clocks (60 ns at 50 MHz) on all eight capture inputs: contact bounce edges, ringing on long encoder or sensor lines. Latency grows by 2 clocks and stays constant, so timestamps keep zero jitter | +987 µm² (+1.9%), measured | +985 µm² (+4.5%), measured | done for the general builds. Tiqora tile: only at the next re-harden. Serial: no, not at 84.6% |
| 2 | **Harden the watchdog, PWM and SPI master** in a general sky130 macro (`sky130-macro-periph`, like `sky130-macro-modes` with `TIQORA_PERIPH_PLUS`) | **done** (v33-periph-target): `targets/sky130-macro-periph.toml`, wrapper `src/targets/tiqora_macro_periph.sv`, G7 program `sw/mkperiphgl.py` | the three peripherals on silicon that can hold them | 67,614 µm² synthesised, 38.3% of the 420 × 420 µm die (measured, Yosys 0.33, `tapeout.py synth`); hardened: 55/55 signoff gates, setup +4.101 ns at max_ss_100C_1v60, hold +0.156 ns at min_ff_n40C_1v95, 63.3% placed utilisation, 102,874 µm² of standard cells, G7 with 6/6 netlist mutants caught (measured, LibreLane 3.0.14, GitHub targets run 51469587577 at b3068f5; without the SPI master run 51456486189 at 1aec2da gave +1.420 ns, +0.162 ns, 60.9%) | n/a | done; the 0.70 ns place-and-route slew limit of the modes target was enough the first time |
| 3 | **Hardware SPI (serial peripheral interface) master** | **done** (v33-periph-target): `src/periph/tp_spi.sv` at `0x38`/`0x3C`, all four modes, behind `TIQORA_PERIPH_PLUS`; before it, `sw/tp_spi.h` bit-banged the general-purpose input/output (GPIO) pins at about 100 kHz (its own documented figure) | about 6 MHz at a clock divider of 4 (estimate: 50 MHz / 2 / 4), so Secure Digital (SD) cards, displays and fast ADCs (analogue-to-digital converters) become usable. Pins: SCK (serial clock) and MOSI (master out, slave in) through the same function routing as PWM on `uo_out`, MISO (master in, slave out) on a `ui_in` pin; the quad SPI (QSPI) memory Pmod keeps `uio` | 1,599 µm² block, measured (`spi_proto`, mode 0 only); as built, with the four modes, the pin routing and the read-back, 2,246 µm² measured (`bash syn/periph_area.sh`, v33-periph-target) | n/a: no processor to drive it | built behind `TIQORA_PERIPH_PLUS` rather than a define of its own: the general builds that hold the watchdog and PWM have room for 2,246 µm² more, it shares their pin routing and register decode (the last two free offsets), and one define keeps one tape-out target and one gate-level bench instead of two |
| 4 | **Periodic auto-rearming deadlines** (a channel re-arms itself `period` ticks after it fires) | **done** for Tiqora's general builds (v39-period): `TPER rs1, rs2` (Xpulse sub-op 4) gives channel rs2 a period; each firing moves the deadline on by it from the deadline that fired, so a late firing does not shift the grid; period 0 is one-shot. `tp_period()` in `sw/tiqora.h`. The shared `src/sync` changed in both repositories with the new tokens behind `TIQORA_MODES` / `TIQORA_PERIPH_PLUS`, so the Tiny Tapeout tile (TPER traps as illegal) and Tiqora-Serial keep identical netlists. `make period` checks all three builds (11 audit mutants caught); docs/images/period_wave.svg is drawn from its trace. In layout (measured, LibreLane 3.0.14): the peripherals macro grows 102,615 to 108,761 µm² of cells and still signs off 55/55 with G7, setup +7.515 ns at max_ss (targets run 52102080641); the modes macro moves from 460 to 470 µm square (at 460 one net went over the fanout limit) and signs off 55/55 with G7, setup +4.867 ns (run 52117172551). Before: a deadline disarms on firing; `tp_pulse_train()` re-arms in software | Tiqora: pulse trains with no processor time and no minimum period set by software. Serial (no processor): its biggest gain, periodic triggers with no host traffic per pulse, where today every deadline is a separate arm command from the host | 32-bit period +4,026 µm² (+7.7%); 16-bit +2,577 µm² (+4.9%), measured | 32-bit +4,188 µm² (+19.3%); 16-bit +2,827 µm² (+13.0%), measured | done for Tiqora's general builds; the shared files changed in both repositories with Serial's netlist unchanged. Serial cannot take it on 1x2 (it would need a host command too); worth it for a Serial on 2x2 |
| 5 | **UART receive FIFO** (4 bytes, first in, first out) | **done** (v37-uartfifo): `src/periph/tp_periph.sv` queues four bytes after the unchanged receiver in every general build (`TIQORA_MODES` or `TIQORA_PERIPH_PLUS`); `UART_STAT` bits 5:3 give the level, overrun drops the newest byte and keeps the four; the tile keeps one byte, netlist identical (`syn/tile_identity.sh`). `make uartq` checks all three builds (6 audit mutants caught); docs/images/uart_queue.svg is drawn from its trace. Both macros re-hardened with it, 55/55 and G7 pass: peripherals +6.042 ns max_ss, 63.2%, +69 cells and +1,608 µm² in layout; modes +5.366 ns, 58.6% (measured, GitHub targets run 52079726827). Before: one byte, with overrun | a host can send a short command while the processor sleeps in `TWAIT` (the wait-for-deadline instruction); today a second byte before the first is read is an overrun | 1,600 µm² block, measured (`fifo_proto`), plus about 300 µm² of read-side changes (estimate) | n/a: Serial's UART is its host port, not a processor peripheral | done for the general builds (they hold it at no risk to the tile); the tile: no |
| 6 | **8-bit PWM for the tile** | no | one PWM pair on the Tiny Tapeout tile | 4,325 µm² block, measured (`pwm8_proto`): +8.3% on the tile, estimate that it overfills the 72% placement | n/a | no |
| 7 | **More capture channels** | no: eight, one per `ui_in` pin | more timestamped inputs | Tiny Tapeout: no free input pins (`uio` is the QSPI Pmod). Any build: the event word has a 3-bit channel field (bits 30:28), so a ninth channel needs a new event format and breaks the `tp_*` API | same pins, same format | no |
| 8 | **Interrupts** | no, by design (`tp_ncore.sv`: "Not implemented, by design: interrupts") | lower average response to an event while the processor computes | a trap entry, saved program counter (PC), enable and pending bits and a vector in the nibble-serial core: 2,000 to 4,000 µm², estimate from the core's per-bit register cost; plus re-running the instruction-set (ISA), architecture and formal suites | n/a | no: an interrupt makes every instruction's timing depend on when it arrives, which is what Tiqora exists to avoid. `TWAIT` and the event wait already resume 10 to 17 clocks after a deadline (`make latency`, measured, README) and the timing unit acts on pins with no software in the path |
| 9 | **Instruction cache** (8 one-word lines, direct mapped, between the core's fetch port and the bus) | **in progress** (v48-branch): `tp_icache` in `src/bus/tp_bus.sv`, instantiated by `src/tp_soc.sv` only when `TIQORA_MODES` or `TIQORA_PERIPH_PLUS` is defined; the tile's netlist is identical (`syn/tile_identity.sh`). A store to a cached word invalidates it; the word the flash stream already stands at is left to the stream, so the cache never costs a preamble (without that rule, 4 lines made `bench_kernel` slower: 41.89 against 40.30). `make icache` checks code rewritten in PSRAM while cached, two functions on the same lines, and the speed (4 audit mutants). Before: every taken branch and every load or store reopened the flash stream, a full preamble; `tp_ncore.sv`'s forward-branch prefetch (#22) gained 1.4% and never closed layout | `bench_kernel` 40.30 → 29.35 clocks per instruction (27% less time), same checksum; `bench_alu` (straight line) unchanged at 18.32 (measured, RTL simulation, `make -C test icache`, `make -C test cpi`). A loop of up to 8 words runs from the cache after its first pass, whatever loads and stores it does | +450 flip-flops, +18,717 µm² for the peripherals build (73,659 → 92,376 µm², `PLUS=1 bash syn/area_sky130.sh`, Yosys 0.33), so the macros grow: peripherals 420 → 460 µm, modes 470 → 500 µm; layout pending | n/a: no processor | general builds only; too big for the tile (its 3x2 placement is already at 70%) |

## Done items, drawn from simulation

Each picture is drawn from the trace its bench prints, and `make
docs` fails if a picture and its trace ever differ.

Rank 1, the capture glitch filter (`make filter-tile`, `make filter-modes`,
`docs/tools/filter_wave.py`):

![Capture glitch filter](images/filter_wave.svg)

Rank 5, the UART receive queue (`make uartq-periph`,
`docs/tools/uart_queue.py`):

![UART receive queue](images/uart_queue.svg)

Rank 4, periodic deadlines (`make period-periph`,
`docs/tools/period_wave.py`):

![Periodic deadlines](images/period_wave.svg)

Rank 3, the SPI master in its four modes, at the pins (`make periph`,
`docs/tools/spi_wave.py`; the bytes are decoded from the drawn pins):

![SPI master, four modes](images/spi_wave.svg)

Rank 2, the hardened peripherals: the PWM channels at the pins, with
mid-period updates (`make periph`, `docs/tools/pwm_wave.py`):

![PWM channels](images/pwm_wave.svg)

Rank 2, the hardened peripherals: the watchdog kicked, starved and fed a
wrong key (`make periph`, `docs/tools/wdog_wave.py`):

![Watchdog](images/wdog_wave.svg)

## Notes on the ranking

- Rank is user gain per µm² on the build that can hold it, then risk. The
  filter is first because it is already-proved RTL behind a parameter.
- **Tiqora-Serial is full.** At 84.6% on 1x2 nothing above fits without a
  larger tile. Its best move is a 2x2 tile (75,603 µm² against the 1x2's 36,347 µm²,
  from `syn/area_sky130.sh`'s tile table), which would take the filter and
  periodic deadlines together (+985 and +2,827 µm², measured) with room for
  the LATE flag again.
- Anything in `src/sync` (rank 4) must stay byte-identical across both
  repositories (`make shared`), so it lands in both at once, with the
  reference model (`test/sync_model.py`) and the formal properties updated
  together.
