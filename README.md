<div align="center">

# Tiqora — a RISC-V microcontroller the size of a grain of salt

**RV32E + 11 Xpulse timing instructions · Tiny Tapeout 3 × 2 tiles · SkyWater sky130 · Apache 2.0 · maintained by [@Normansrule](https://github.com/Normansrule)**

[**Open the website ▶**](https://normansrule.github.io/tiqora-skywater130/) · [**Quick start**](#quick-start) · [**Status**](#status) · [**How it works**](#inside)

<img src="docs/images/hero.svg" width="100%" alt="Tiqora, a RISC-V microcontroller the size of a grain of salt. Beside the name, the 3 × 2 tile die with every module packed by its measured cell area and coloured by category, and the TRIG0 pin rising on the recorded deadline tick.">

<sub>Banner drawn by <code>docs/tools/hero.py</code> from the measured cell area per module, the atlas categories and the recorded deadline; <code>make -C test docs</code> fails if it drifts.</sub>

</div>

Everything in this repository, explained and explorable in your browser: watch the chip run, fire a deadline of your own, open the chip atlas and check the evidence behind every number. No install, works on a phone.

![A deadline recorded from the RTL: TIME, TARM and TWAIT, then TRIG0 rises on exactly the programmed tick](docs/images/explorer/tour.gif)

<sub>Recorded, not drawn: one window of `make -C test tour`, a simulation of the submitted top module
with flash and RAM models on its pins, rendered by `docs/tools/readme_media.py`.
[Still image](docs/images/explorer/tour.png) for readers with motion turned off.</sub>

<p align="center">
<a href="docs/images/cards/time.svg"><img src="docs/images/cards/time.svg" width="49%" alt="Time as an operand: TRIG0 rises on exactly the tick it was armed for, with no software in the path."></a> <a href="docs/images/cards/core.svg"><img src="docs/images/cards/core.svg" width="49%" alt="Nibble-serial RV32E: One 4-bit adder does every 32-bit add in eight clocks. Register file: 11,322 µm², against 21,837 µm²."></a><br>
<a href="docs/images/cards/die.svg"><img src="docs/images/cards/die.svg" width="49%" alt="Six tiles, 420 €: 50,965 µm² of standard cells, 44% of the 3 × 2 die, measured with Yosys 0.33 before placement."></a> <a href="docs/images/cards/evidence.svg"><img src="docs/images/cards/evidence.svg" width="49%" alt="Evidence on every number: Each result says measured, estimated, failed or not done, with the command and version behind it."></a>
</p>

<sub>Feature cards drawn by `docs/tools/cards.py` from the recorded deadline, the recorded add, the measured area and `docs/progress.json`; every number on them is quoted from this README, and `make -C test docs` fails if one drifts. They follow your light or dark setting.</sub>

<details><summary><b>Key features, as text</b></summary>

- **Time as an operand.** Eleven Xpulse instructions read the timebase, arm a deadline, wait
  for it and pop timestamped pin edges. The trigger pin fires on the programmed tick with no
  software in the path.
- **Nibble-serial RV32E.** One 4-bit adder does every 32-bit add in eight clocks while the
  register file rotates past it. That is what makes it small.
- **Runs real C**, compiled with Clang, from QSPI (quad serial peripheral interface) flash or
  loaded over USB serial with no flasher.
- **Evidence on every number.** Each result in this README says whether it was measured (and
  with which command and version), estimated, failed or not done yet.
- **An explorer you can open offline**: recorded tours of the running chip, a lab where you fire
  your own deadline, and a zoom from a grain of salt down to one flip-flop.

</details>

> **Tiqora was called TinyPulse until October 2026.** Old links redirect; the C API, opcodes,
> register map and bootloader protocol are unchanged, and `#include "tinypulse.h"` still works.

**A complete 32-bit microcontroller for six Tiny Tapeout tiles (a 3 × 2 block, 0.115 mm² of die, 420 €).**
It runs RISC-V code from a 16 MB flash chip, or straight from a USB (Universal Serial Bus)
serial link with no programmer, has 16 MB of RAM (random-access memory), 8 inputs, 8 outputs,
a UART (universal asynchronous receiver-transmitter, a serial port) for `printf`, and something no
ordinary microcontroller has: **instructions that treat time as an operand.** It timestamps pin
edges in hardware and fires output pulses on the exact clock tick it was told to (cycle-exact
relative to the supplied clock; oscillator error and pad delay are separate matters).

**It exists as tested RTL (register-transfer level: the hardware description a chip is built
from), and as a layout, not yet as a chip.** At 3 × 2 tiles the Tiny Tapeout GDS, pre-flight and
gate-level workflows pass on `main` (GitHub run 40431523830, commit 3684851). Nothing has run on silicon or on a real FPGA (field-programmable
gate array) board.

It's for people who need a pin to move on an exact clock tick (lab triggers, test benches,
pulse trains, timestamping) and would rather write that in C than in Verilog, and for anyone
curious how small a whole computer can get.

### Your first five minutes

1. **Fire a deadline of your own** on the [overview](https://normansrule.github.io/tiqora-skywater130/#dl-h): choose a tick and watch TRIG0 land on it, computed from the recorded tour.
2. **Open the logic** [one level down](https://normansrule.github.io/tiqora-skywater130/#sc-h): step the deadline channel clock by clock, then choose any part of the drawing to light its wires and read its line of RTL.
3. **Run the chip yourself** from a clone, no board needed: `cd test && make run PROG=../sw/examples/hello.c` (see [Try it today](#try-it-today-on-the-simulated-chip)).

### Explore it

| | |
|---|---|
| [**Overview**](https://normansrule.github.io/tiqora-skywater130/index.html) | fire a deadline of your own; scroll from a grain of salt down to one flip-flop; what goes in, what happens inside, what comes out, what is proven |
| [**Tours**](https://normansrule.github.io/tiqora-skywater130/tours.html) | six sequences recorded from the RTL, with play, step, scrub and captions; change the operands of an add and watch the register ring turn nibble by nibble |
| [**Chip atlas**](https://normansrule.github.io/tiqora-skywater130/atlas.html) | every block from the elaborated RTL: ports, legal values, behaviour, tests, connections you can follow |
| [**Physical design**](https://normansrule.github.io/tiqora-skywater130/physical.html) | measured cell area per block against the 3 × 2 die, what the layout run showed, and the routed layout to zoom into, down to every wire, with a clock edge you can send |
| [**Inside a gate**](https://normansrule.github.io/tiqora-skywater130/views.html) | one design at four depths, linked: the RTL, the sky130 gates synthesis made from it, any gate as transistors you can switch, and its layout; plus both state machines and the RISC-V instructions the core decodes. Every view is checked against the next ([notes](docs/views/NOTES.md)) |
| [**Evidence**](https://normansrule.github.io/tiqora-skywater130/evidence.html) | the ladder from RTL tests to silicon, with the command behind every rung |
| [**Design review**](https://normansrule.github.io/tiqora-skywater130/review.html) | the whole chip as a slide deck in the order a tape-out course reviews one: motivation, area, timing, the tape-out and FPGA flows, the bring-up ladder, the verification plan, risks; arrow keys, O for the overview, S for the speaker view with notes and a clock, P to print |
| [**Verification plan**](docs/VPLAN.md) | every feature against every way it is checked (simulation, formal, gate level, FPGA, bring-up), each name looked up in the real Makefiles, proofs and tests on every build; gaps are named with their reason |

Each page is one self-contained file: open `docs/site/index.html` from a clone and it works offline.
The links above are the GitHub Pages copy, published by `.github/workflows/pages.yaml` on every push to
`main`; should it ever be down, the same pages open [through htmlpreview](https://htmlpreview.github.io/?https://github.com/Normansrule/tiqora-skywater130/blob/main/docs/site/index.html).

![The overview's opening shot: Tiqora's name above its real routed layout, tilted in perspective and settling flat as you scroll](docs/images/explorer/site-hero.jpg)

| Fire a deadline | The zoom's last view |
|---|---|
| ![The overview's deadline lab: TRIG0 armed on tick 393 rises on the chosen tick, computed from the recorded tour](docs/images/explorer/site-deadline.png) | ![The die zoom on one sky130 D flip-flop: diffusion, polysilicon, local interconnect, contacts and metal 1 as translucent colour on black](docs/images/explorer/site-zoom.png) |

![The tour player on the recorded deadline: controls, caption and the waveform of TIME, TARM, TWAIT and TRIG0](docs/images/explorer/site-tours.png)

<sub>Photographed from the built pages by `docs/tools/site_shots.py`: the opening shot a little way into its scroll, the rest with reduced motion on.</sub>

![Tiqora: what enters (QSPI Pmod, pin edges, clock and reset), what happens inside (QSPI controller, bus, boot ROM, nibble-serial core, timing unit, UART and GPIO), what comes out (uo_out triggers, flags and UART TX)](docs/images/explorer/flow.svg)

| | |
|---|---|
| **Instruction set** | RV32E (all 37 base instructions) + 11 **Xpulse** timing instructions |
| **Core** | nibble-serial: 4 bits per clock, 15 × 32-bit registers |
| **Clock** | 50 MHz target; 20 ns timestamp resolution |
| **Memory** | 16 MB QSPI flash (code) + 2 × 8 MB QSPI RAM (data), via the Tiny Tapeout QSPI Pmod |
| **I/O** | 8 inputs · 8 outputs · UART on the demo board's USB bridge |
| **Timing** | 32-bit timebase with rate trim · 2 deadline triggers · 8 capture channels · event queue |
| **Programming** | through the demo board's own USB-C port, a USB-UART adapter, or the flasher |
| **Speed** | 18.3 clocks per instruction on straight-line code, 40.3 on a mixed sort/checksum/CRC benchmark (measured, RTL simulation, v20): 2.7 and 1.2 million instructions/s at 50 MHz. The general builds (modes, peripherals) add an 8-line instruction cache: 29.35 on the same benchmark, 1.7 million instructions/s (measured, RTL simulation, v48, `make -C test icache`) |
| **Logic timing** | 8.98 ns worst path at the slow corner against 20 ns (estimate before wires, `make timing`, branch timing-speed-2 6966205; was 12.45 ns on main 3684851); routed: +7.82 ns typical, +1.15 ns at the worst slow corner (measured, GitHub run 50600021640, branch v29-slew c09e59f; +2.86 ns before the slew repair, run 43126414733) |
| **Area** | 50,965 µm² of standard cells, 44% of the 3 × 2 die (measured, `make area`, Yosys 0.33, main 3684851, 2026-10-27, with the cells this design's flow excludes (src/synth_exclude.cells) removed; before placement) |
| **Cost** | 3 × 2 Tiny Tapeout tiles = 420 € (70 € a tile, the price this README has always used) |
| **Verification** | 495 checks in 18 suites and 6 cocotb tests on RTL; the official RISC-V tests 37/37; cocotb on a sky130 gate netlist (measured, main 3684851, 2026-10-27) |

**Contents:** [Status](#status) · [Quick start](#quick-start) · [What it looks like](#what-it-looks-like) · [How small?](#how-small) · [Pinout](#pinout) · [Inside](#inside) · [Memory map](#memory-map) · [Instruction set](#instruction-set) · [Try it today, on the simulated chip](#try-it-today-on-the-simulated-chip) · [Run it on an FPGA today: Digilent Basys 3](#run-it-on-an-fpga-today-digilent-basys-3) · [Using it](#using-it) · [Verification](#verification) · [Design](#design) · [Repository](#repository) · [Maintainer](#maintainer)

## Status

Where the Tiny Tapeout tile stands on the way to silicon. Each rung needs the one before it.

| Stage | State | Evidence |
|---|---|---|
| RTL tested | ✅ done | 495 checks, 6 cocotb tests, official RISC-V tests 37/37, recorded tour 15/15 (`make -C test sim`, `make -C test act`; main 3684851, 2026-10-27) |
| Formally checked | ✅ done | 17 proofs. 9 bounded 8 clocks from reset then 4-induction (timebase, deadline comparator armed and free-running, event queue, capture lanes plain and with the glitch filter, rotating register file, the UART's 8N1 framing: transmit at every divisor, receive against a ghost sender). 5 by Yosys SAT temporal induction: the QSPI bus at its pins against a ghost flash and RAM (never both selected, no bus fight, the right command, address and dummy clocks, the word read is the one asked for, streamed fetches never misaligned), TWAIT leaving on its exact tick, wrap-safe (with and without the modes), the TPU accumulator and the mode switch. 2 combinational SAT proofs: the GPU byte lanes and the TPU's signed byte products, for every input. And the whole chip's reset at the pins from any state (a SAT check over two clocks of reset with every flip-flop free). 47 of 47 mutants caught, each by a failing proof (`make -C test formal formal-mutants`; v28, 2026-12-20, Yosys 0.33, z3 4.8.12). The QSPI proof found a real defect: a store to a flash address drove the data lines after the flash's dummy clocks, where the flash drives them; now the store is dropped and the lines are left to the flash (+3.7 µm² block area, measured v28, `python3 docs/tools/atlas.py --area`, Yosys 0.33). 5 speed rewrites proven equivalent to the plain logic they replaced (`make -C test equiv`; branch datasheet on blueprint 58c97dc, 2026-11-28) |
| Synthesized | ✅ done | 50,965 µm², 1,191 flip-flops, 6,099 cells (`make -C test area`); gate-level simulation 5 pass, 1 skipped by design (`make -C test gl`; main 3684851, Yosys 0.33, 2026-10-27) |
| Placed and routed | ✅ done | 3 × 2, placement density 50: the `gds` and `precheck` workflows pass on `main` (GitHub run 40431523830, LibreLane 3.0.14, commit 3684851; the flow reports DRC, LVS and antenna passed); gate-level cocotb on that netlist passes (`gl_test`, same run) |
| Timing checked | ✅ met at every corner | setup slack +9.78 ns at the typical corner (nom_tt_025C_1v80), +6.54 ns at nominal slow (nom_ss_100C_1v60) and +6.31 ns at the worst slow corner (max_ss_100C_1v60); hold met at every corner (worst +0.088 ns); routing DRC 0, Magic DRC 0, LVS 0, antenna 0; 0 slew, capacitance and fanout violations at all 9 corners (worst slew 0.650 ns against 0.75 ns); signoff audit 7/7; core utilisation 70.3%; pre-flight and gate-level test pass (GitHub run 51706009478, branch v34-timing b495d97, 2026-12-25, LibreLane 3.0.14, open_pdks 8afc8346; the same layout on an AMD EPYC 9V45 and an Intel Xeon 8573C runner, runs 51693551866 and 51706009478). At 20 ns (50 MHz) the chip meets timing at every corner: its slowest path needs about 13.7 ns at the slowest corner (≈73 MHz), estimate from the slack; the Tiny Tapeout pads cap the clock at 66 MHz in and 33 MHz out. The v34 gain is a flow setting: the resizer repairs setup only up to its margin, and at 1.0 / 0.5 ns it stopped as soon as the chip passed, leaving about 7 ns of delay cells used as wire buffers on the slowest path (+1.441 ns, run 51690200004); at 8.0 / 6.0 ns it keeps going, for +1.0 point of utilisation (src/config.json lists every margin measured). Earlier: the slew repair took the slowest corner from +2.86 ns (run 43126414733) to +1.28 ns (run 44119238814), and v29 ended at +1.15 ns (run 50600021640). At the typical corner the figure is set by a path from the `rst_n` pin to an output pin, which is timed against Tiny Tapeout's assumed pad delays. Before the speed work (main 3684851, GitHub run 40624722131) the slowest corner missed by 2.30 ns (≈45 MHz, the rating accepted on 2026-11-01). The `gds` workflow does not fail on timing |
| Submitted, fabricated, measured | ⬜ not yet | no chip exists |
| FPGA board | ⬜ not yet | the Basys 3 design passes in simulation and its open-flow bitstream passes at the pins in gate-level simulation; nothing has run on a board |

**[Preliminary datasheet](docs/DATASHEET.md)**: pins, registers, Xpulse encodings, timing, reset, limitations and status on one page, generated from the RTL, `info.yaml` and `docs/progress.json` by `docs/tools/datasheet.py`. Every number is labelled measured (version, command), by design (RTL file) or estimate, and `make -C test docs` fails if a claim stops matching the test or RTL line behind it.

<!-- progress:begin (generated by docs/tools/progress.py from docs/progress.json; do not edit) -->

### Progress

Where Tiqora stands on the way to silicon. Every ✅ and 🔄 below names the version and the command that measured it; re-run the command to check it.

| Milestone | Progress | Step | State | Evidence or next step |
|---|---|---|---|---|
| **FPGA simulation** | `██████████` 3/3 | core and SoC RTL suites | ✅ | 495 checks in 18 suites, plus 6 cocotb tests; measured (main 3684851, 2026-10-27, `make -C test sim`) |
|  |  | official RISC-V tests (RV32E) | ✅ | 37/37; measured (main 3684851, 2026-10-27, `make -C test act`) |
|  |  | whole Basys 3 design in simulation | ✅ | 33 checks across 5 programs; measured (v23, 2026-12-12, `make -C fpga/basys3 sim`) |
| **CPU / GPU / TPU modes** | `████████░░` 4/5 | Python model, directed, random and mutant tests | ✅ | 230 checks, seeds 1 to 6; 8 of 8 mutants caught; measured (v20 modes, 2026-10-18, `make -C test modes SEED=1`) |
|  |  | Tiny Tapeout tile unchanged with the modes off | ✅ | gate netlist byte-identical, 6047 cells; measured (v20 modes, 2026-10-18, `bash syn/tile_identity.sh v20`) |
|  |  | CPU, GPU, TPU, CPU program at the Basys 3 pins (simulated) | ✅ | 9 checks; 25 printed lines match sw/modes_model.py; measured (v20 modes, 2026-10-18, `make -C fpga/basys3 sim-modes`) |
|  |  | the same program on a real Basys 3 | ⬜ | next: load build/qualify/tiqora_basys3_qualify.bit, run python3 fpga/basys3/qualify.py -p PORT, then make bit && make prog with modes_demo |
|  |  | full sky130 chip with the modes | ✅ | sky130 hard macro with the modes, 470 x 470 µm, 25 ns: 55/55 signoff gates (setup +4.867 ns max_ss_100C_1v60 with the capture glitch filter, the UART receive queue and periodic deadlines (+5.366 ns at 460 x 460 without periodic deadlines, +6.250 ns with the filter alone, +4.837 ns with neither), +1.070 ns before the resizer setup margins were raised; hold +0.089 ns min_ff_n40C_1v95, DRC/LVS/antenna 0, util 61.2%) and G7: the routed netlist in lockstep with the TIQORA_MODES RTL on the CPU -> GPU -> TPU -> CPU program, 175 result slots and 46 traps checked, 4/4 netlist mutants caught; measured (v34-timing b495d97, 2026-12-25, `python3 syn/targets/tapeout.py harden sky130-macro-modes (targets run 52079726827)`) |
| **Watchdog, PWM and SPI master** | `██████████` 3/3 | Python model and pin-level C program test | ✅ | 37 checks; 1,363,078 pin values and 71 loads match sw/periph_model.py; 26 of 26 audit mutants caught; measured (v33-periph-target b3068f5, 2026-12-23, `make -C test periph SEED=1`) |
|  |  | Tiny Tapeout tile unchanged with the peripherals off | ✅ | gate netlist identical, 6090 cells; measured (v33-periph-target b3068f5, 2026-12-23, `bash syn/tile_identity.sh v31-modes`) |
|  |  | full sky130 chip with the peripherals | ✅ | sky130 hard macro with the watchdog, PWM and SPI master, 420 x 420 µm, 25 ns: 55/55 signoff gates (setup +7.515 ns max_ss_100C_1v60 with the capture glitch filter, the UART receive queue and periodic deadlines (+6.042 ns without periodic deadlines, +6.655 ns with the filter alone, +6.649 ns with neither), +4.101 before the resizer setup margins were raised; hold +0.086 ns min_ff_n40C_1v95, DRC/LVS/antenna 0, util 67.0%) and G7: the routed netlist in lockstep with the TIQORA_PERIPH_PLUS RTL on periph_gl.hex (12 result slots, 2 watchdog resets, 72,084 pin values checked by the model), xpulse, isa and wrap; 6/6 netlist mutants caught; measured (v34-timing b495d97, 2026-12-25, `python3 syn/targets/tapeout.py harden sky130-macro-periph (targets run 52079726827)`) |
| **Basys 3 board** | `███████░░░` 5/7 | bitstream from the open flow | ✅ | Yosys + nextpnr-xilinx + prjxray bitstream; clk50 102.49 MHz, PASS at 50 MHz; measured (v23, 2026-12-12, `make -C fpga/basys3 bit-open`) |
|  |  | gate netlist of the bitstream at the pins | ✅ | 4/4; measured (v20, 2026-10-18, `make -C fpga/basys3 netlist`) |
|  |  | CPU, GPU, TPU demo on the bitstream's gate netlist | ✅ | 4/4; every serial character matches sw/modes_model.py; measured (v20 modes, Yosys 0.70, 2026-10-18, `make -C fpga/basys3 netlist-modes`) |
|  |  | qualification bitstream and its checker | ✅ | bitstream built, clk50 PASS at 50 MHz; qualify.py self-test 8/8 and the program on the simulated board 7/7 (make -C test basys3-qualify); measured (v23, 2026-12-12, `make -C fpga/basys3 bit-open-qualify`) |
|  |  | qualification program on the bitstream's netlist | ✅ | 7/7 at the board pins: transcript exact, 5 TRIG0 pulses, 50 MHz timebase (Yosys 0.71); measured (v24, 2026-12-13, `make -C fpga/basys3 netlist-qualify`) |
|  |  | Vivado bitstream | ⬜ | next: make bit in fpga/basys3 on a machine with Vivado |
|  |  | running on a real board | ⬜ | next: load build/qualify/tiqora_basys3_qualify.bit and run python3 fpga/basys3/qualify.py -p PORT; it writes qualify_report.md |
| **Tiny Tapeout GDS and pre-flight** | `██████████` 3/3 | cell area after synthesis, before placement | ✅ | 50,965 µm², 1191 flip-flops: 44% of 3x2, with the cells this design's flow excludes (src/synth_exclude.cells) removed; measured (main 3684851, Yosys 0.33, 2026-10-27, `make -C test area`) |
|  |  | place and route at 3x2 | ✅ | GDS at 3x2, placement density 50: the flow reports DRC, LVS and antenna passed; cocotb passes on the routed netlist; measured (main 3684851, LibreLane 3.0.14, `GitHub run 40431523830: gds and gl_test`) |
|  |  | Tiny Tapeout pre-flight | ✅ | pass; measured (main 3684851, `GitHub run 40431523830: precheck`) |
| **sky130 timing** | `██████████` 3/3 | logic timing before wires, 50 MHz | ✅ | worst path 8.98 ns at ss_100C_1v60 (4.68 ns typical), budget 20 ns, before wire delay (main 3684851: 12.45 ns / 6.04 ns); measured (branch timing-speed-2 6966205, Yosys 0.70, 2026-11-02, `make -C test timing`) |
|  |  | gate-level simulation on a sky130 netlist | ✅ | 6 pass, 1 skipped by design (the timebase now also checked from the pins alone); measured (v27, Yosys 0.33, 2026-12-18, `make -C test gl`) |
|  |  | signoff timing after routing | ✅ | setup +9.78 ns typical, +6.54 ns nom_ss, +6.31 ns max_ss (0 violations; v29 +1.15 ns, v32-ttrobust2 +1.441 ns before the setup-margin change); hold met (worst +0.088 ns); 0 slew, cap and fanout violations; DRC 0, LVS 0, antenna 0; signoff audit 7/7; precheck and gl_test pass; measured (branch v34-timing b495d97, 2026-12-25, LibreLane 3.0.14, open_pdks 8afc8346, `GitHub run 51706009478: gds, signoff timing per corner`) |
| **Silicon** | `█████░░░░░` 2/4 | bring-up ladder against a simulated demo board | ✅ | tpboot.py's seven rungs pass on a good simulated chip and stop at the right rung, with its likely cause, for a fault at each one; 32 checks; measured (v26, 2026-12-17, `make -C test bridge`) |
|  |  | bring-up ladder at the RTL pins | ✅ | the qualification program loaded through the boot ROM at 9600 baud, its transcript exact, TRIG0 pulsed 5 times, the timebase matching the clock, a pin held 5000 clocks captured as two events exactly 5000 ticks apart; 11 checks; measured (v26, 2026-12-17, `make -C test demoboard`) |
|  |  | shuttle submission | ⬜ | next: the owner's step; a clean GDS and pre-flight exist at 3x2, and routed timing meets 50 MHz at every corner |
|  |  | first chip tested | ⬜ | next: after the shuttle returns |

✅ done · 🔄 in progress · ⬜ not started · ⛔ blocked. Only measured results count as done.

<!-- progress:end -->

## Quick start

Everything below runs on the simulated chip; you need Icarus Verilog 12 and Python 3
([docs/TESTING.md](docs/TESTING.md) lists the rest).

```sh
make -C test tour                  # the recorded tour: 15 checks, writes test/tour.log
python3 docs/tools/traces.py       # turn that recording into the explorer's tours
make -C test sim                   # every self-check suite
```

Then open `docs/site/index.html` in a browser. The pages are self-contained files with no
network loads, so they work offline and from a clone.

## What it looks like

**Watch it run.** Every recorded tour also plays as an animation: a cursor sweeps the window
from caption to caption and uncovers the waveform the simulation wrote. This one is the whole
tour program, reset to `HALT`; the others sit next to the part of this README they show
(reset and fetch under [Memory map](#memory-map), the add under [Inside](#inside), the deadline
and the capture queue under [Instruction set](#instruction-set) and [Try it](#try-it-today-on-the-simulated-chip)).

![Recorded from the RTL: the whole tour program from reset to HALT, its instructions, core states and pins](docs/images/motion/overview.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=overview). With reduced motion on, it is a still of the whole window.</sub>

**From the board to the silicon.** The chip would arrive in a QFN package on a carrier board that
plugs into the demo board; inside, every project on the shuttle shares one die behind a
multiplexer, and Tiqora is one 3 × 2 block of tiles on it:

![From the demo board to Tiqora's tiles on the die](docs/images/board_to_silicon.svg)

<sub>A drawing, not to scale. The same journey with real dimensions follows.</sub>

**On the Tiny Tapeout chip, in millimetres.** The QFN-64 package is 9.00 mm square. The die
inside is 3.588 × 5.188 mm: 44 GPIO pads and 23 power, ground, corner and reset pads around a
3.167 × 4.767 mm user area, which holds 480 tile slots of 161.00 × 111.52 µm on a 173.88 µm
pitch. Tiqora is one 3 × 2 block of them, 508.76 × 225.76 µm (0.509 × 0.226 mm, 0.115 mm²),
0.76% of the user area:

![To scale, in mm and µm: the QFN-64 package, the 3.588 × 5.188 mm die with its pad ring and 480 tile slots, the tile grid around Tiqora, and Tiqora's 508.76 × 225.76 µm block](docs/images/tt_floorplan.svg)

<sub>Drawn by `docs/tools/tt_floorplan.py` from the sources, each pinned to a commit in
`docs/tools/tt_chip.json`: the die and pads from efabless/caravel's openframe layout
(`caravel_openframe.mag`, `chip_io_openframe.mag`), the tile grid computed from tt-multiplexer's
`cfg/sky130.yaml` and checked by `make docs` against all 12 sizes in tt-support-tools'
`tile_sizes.yaml`, and Tiqora's block from the routed run's `design__die__bbox` (GitHub run
44119238814). Tiny Tapeout assigns the slot at tape-out, so the one shown is an example; the
die's position in the package is not published, so it is drawn centred.
[Step through it](https://normansrule.github.io/tiqora-skywater130/physical.html#on-the-chip).</sub>

**Where the area goes, to scale.** Each block's measured cell area from synthesis, laid out in
the real 508.76 × 225.76 µm die outline. This is a treemap of measured numbers, not a
placement; the routed layout follows below.

![Treemap of each block's synthesized cell area inside the 3x2 die outline](docs/images/explorer/area_treemap.svg)

**The real layout, routed.** Every cell where the placer put it and every wire the router drew,
from a local LibreLane 3.0.14 run of `src/config.json` at 3x2 (routed with 0 violations):
`docs/tools/routed_map.py` reads the run's DEF into `docs/site/data/routed.json` and
`docs/tools/routed_render.py` draws it. Only the colours are chosen: each metal layer has its own,
and where layers cross they add.

![The routed 3x2 layout of Tiqora: standard-cell rows under a dense mesh of metal wiring, each metal layer a different colour](docs/images/routed.jpg)

**A clock edge, travelling.** The same layout dimmed, with the clock tree lit in the order an edge
reaches it: from the `clk` pin through 4 levels of clock buffers to all 1,191 flip-flops, which flash.

![The clock tree of the routed layout lighting up level by level from the clk pin until every flip-flop flashes](docs/images/routed_clock.gif)

<sub>[Still image](docs/images/routed_clock.png) for readers with motion turned off. [Explore it on the website](https://normansrule.github.io/tiqora-skywater130/physical.html#routed-h): zoom, pan, turn layers on and off, and send the edge yourself.</sub>

**An illustration, not a placement.** Every real sky130 cell of the synthesized design, drawn
with its real geometry but packed into rows block by block by a simple script
(`docs/tools/layout_preview.py`); a placer would put them elsewhere:

![Illustration: Tiqora's real sky130 cells packed into rows block by block, not a placement](docs/images/layout_blocks.png)

**One flip-flop, taken apart.** The register file is 480 copies of this cell. Its real
manufacturing layers — N-well, diffusion, polysilicon gates, contacts, local interconnect, vias,
metal 1 — separate and rejoin:

![One sky130 D flip-flop exploded into its manufacturing layers](docs/images/flipflop_exploded.svg)

The older single-page explorer, [docs/explorer.html](docs/explorer.html), is still here; its
zoom from the tile to transistors is drawn from the same row-packed illustration, not from a
routed layout. The [explorer site](docs/site/index.html) replaces it.

## How small?

![Tiqora next to a human hair, a grain of salt and a red blood cell](docs/images/scale.svg)

The whole chip — CPU, 480 flip-flops of registers, memory controller, timing unit, UART and
GPIO — is a block of six tiles about 509 µm by 226 µm. A strand of hair is about 70 µm wide; a grain of table salt is
about 300 µm.

![Transistor-level close-up of the register file](docs/images/layout_zoom.png)

<sub>A 24 × 14 µm window into the register file: real sky130 D flip-flops. Red is
polysilicon (transistor gates), green is diffusion, white squares are contacts, blue
hatching is local interconnect. Every other row is mirrored so neighbours share a power rail.</sub>

### Manufacturing facts

| | |
|---|---|
| Process / PDK | SkyWater SKY130 (130 nm), sky130A from open_pdks `8afc8346`, cells `sky130_fd_sc_hd` |
| Die area | 508.76 × 225.76 µm = 114,858 µm² (3 × 2 Tiny Tapeout tiles) |
| IOs | 24 general-purpose (8 in, 8 out, 8 bidirectional) + `clk` + `rst_n`, all used; whole chip: 64-pin QFN |
| IO cell | `sky130_ef_io__gpiov2_pad`, 80.000 µm wide (its pitch when abutted) × 197.965 µm, from the PDK's LEF |
| Metal layers | li1, met1 to met4 used; met5 is Tiny Tapeout's power grid |
| Power | core 1.8 V (`VPWR`), ground 0 V (`VGND`), pad IO 3.3 V on the demo board (1.71 to 5.5 V allowed) |
| Other IP needed | Tiny Tapeout pad ring, multiplexer and power grid; QSPI Pmod (flash + PSRAM) off chip |

Every row with its source file, command or GitHub run, including how to read the IO cell
pitch yourself: [docs/MANUFACTURING.md](docs/MANUFACTURING.md). What it is good for at 130 nm
and on smaller processes: [docs/APPLICATIONS.md](docs/APPLICATIONS.md). Tape-out and FPGA
references: [docs/LIBRARY.md](docs/LIBRARY.md).

## Pinout

**Every pin, where it really is.** All 43 pins of the tile sit on metal 4 along its top edge, at
the exact positions from Tiny Tapeout's own 3 × 2 template, above the design's real cells. The
band names each one with its function; the pulses show which way signals flow:

![All 43 pins of the 3x2 tile at their real positions](docs/images/pin_map.svg)

**What each pin connects to.** The complete system — the QSPI memory Pmod, the demo board's
RP2350 as clock, reset and USB-serial bridge, plus sensors in and triggers out:

![Every Tiqora pin wired to the device it connects to](docs/images/connections.svg)

The same pins, by function:

![Tiqora pinout](docs/images/pinout.svg)

| Pin | Function | Pin | Function (reset) / GPIO |
|---|---|---|---|
| `ui[0]` | IN0 · capture 0 · QSPI latency bit 0 at reset | `uo[0]` | TRIG0 deadline trigger / OUT0 |
| `ui[1]` | IN1 · capture 1 · latency bit 1 | `uo[1]` | TRIG1 deadline trigger / OUT1 |
| `ui[2]` | IN2 · capture 2 · latency bit 2 | `uo[2]` | EVT — an event is waiting / OUT2 |
| `ui[3]` | **UART RX** · capture 3 | `uo[3]` | OVF — event queue overflowed / OUT3 |
| `ui[4]` | IN4 · capture 4 | `uo[4]` | **UART TX** / OUT4 |
| `ui[5]` | IN5 · capture 5 | `uo[5]` | HALT — ECALL/EBREAK reached / OUT5 |
| `ui[6]` | IN6 · capture 6 | `uo[6]` | ILLEGAL instruction seen / OUT6 |
| `ui[7]` | IN7 · capture 7 · **BOOT**: high during reset runs the UART bootloader | `uo[7]` | HEARTBEAT ≈ 3 Hz / OUT7 |

**Every output pin is either a GPIO or its built-in function, chosen per pin by `GPIO_SEL`.**
At reset all eight show their functions, so a freshly powered chip is observable with no
software: the heartbeat blinks, UART TX idles high, HALT lights when a program ends.

`uio[0..7]` connect to the **Tiny Tapeout QSPI Pmod** in its standard pinout (CS0 flash, SD0,
SD1, SCK, SD2, SD3, CS1 RAM A, CS2 RAM B). While reset is held, all eight are released so the
demo board's RP2040 can program the flash without unplugging anything.

**No setup script needed.** The Pmod's flash (W25Q128JV) and RAMs (APS6404L) power up in slow
single-bit mode. Two microseconds after every reset, Tiqora wakes them itself: it puts the
flash into continuous quad read and both RAMs into quad (QPI) mode, and it does this correctly
whether the chips are fresh from power-up or were left in fast mode by a previous run.

## Inside

![Block diagram](docs/images/block_diagram.svg)

### Blueprint: the whole design on one sheet

[![Tiqora drawn as a blueprint: every block with its measured area and flip-flops, every bus with its width, the Tiny Tapeout pins around the top level, and the cell area packed to scale inside the die outline](docs/images/blueprint.svg)](docs/images/blueprint.svg)

<sub>Drawn, never hand-edited, by `docs/tools/blueprint.py` from `docs/site/data/atlas.json`, which
`docs/tools/atlas.py` builds from Yosys elaborating the submitted RTL. Areas are measured
(Yosys 0.33, sky130_fd_sc_hd typical corner, per module before placement); view A is to scale, the
schematics are not. `make -C test docs` checks that every block, net and number on the sheet matches the
atlas, that no wire crosses a box, and that eight broken copies are caught (`blueprint.py --mutants`).
[Open the interactive sheet](https://normansrule.github.io/tiqora-skywater130/blueprint.html): Tab or click a block for its ports, connections and tests;
Enter on a block with a balloon jumps to its detail. `make -C test blueprint` also drives that page in a browser.</sub>

### Design review: tape-out, bring-up, FPGA

| The tape-out flow | Where the area goes | The bring-up ladder |
|---|---|---|
| [![The tape-out flow slide: every step from RTL to first silicon, each marked done or not yet with the run that measured it](docs/images/explorer/review-flow.png)](https://normansrule.github.io/tiqora-skywater130/review.html) | [![The area slide: the total, every block biggest first, and a look inside the biggest](docs/images/explorer/review-area.png)](https://normansrule.github.io/tiqora-skywater130/review.html) | [![The bring-up ladder slide: each rung, what it observes and what passing proves](docs/images/explorer/review-ladder.png)](https://normansrule.github.io/tiqora-skywater130/review.html) |
| **The verification plan** | **The speaker view (S)** | |
| [![The verification-plan slide: every feature against simulation, formal, gate level, FPGA and bring-up, each cell naming its real checks and how many deliberate breaks they catch, gaps hatched with their reason](docs/images/explorer/review-matrix.png)](docs/VPLAN.md) | [![The speaker view: the current slide large, the next one small, the notes for this slide, a talk clock, a slide clock and the pace against the planned length](docs/images/explorer/review-speaker.png)](https://normansrule.github.io/tiqora-skywater130/review.html) | |

<sub>[Open the deck](https://normansrule.github.io/tiqora-skywater130/review.html): one self-contained page, 16:9 slides, prints one slide per page.
Generated by `docs/tools/review.py` from `docs/review.json`, `docs/progress.json`, `docs/datasheet.json`, the atlas and `info.yaml`:
every number on a slide is a measurement with its version and command, a design fact with the file that states it, or an estimate with its basis,
and `make -C test docs` fails if a slide states a number its source does not (`review.py --mutants` breaks the deck on purpose to show it does).
The bring-up ladder is real code: `tpboot.py` on the demo board climbs seven rungs, pins to capture, and stops at the first that fails with its likely cause. Pictures by `docs/tools/site_shots.py`.</sub>

### Why nibble-serial

The biggest block on a small RISC-V chip is the register file, and most of its area isn't
storage — it's the multiplexers that pick one of 16 registers, 32 bits at a time. Tiqora
reads registers **4 bits at a time**, so those multiplexers shrink eightfold. Measured against
the real sky130 library:

| Register file design | Area |
|---|---:|
| Conventional: two 32-bit read ports | 21,837 µm² |
| One 32-bit read port | 18,155 µm² |
| **Tiqora: two 4-bit ports, rotating** | **11,322 µm²** |

Every register rotates by one nibble on every clock, in lockstep with a 3-bit phase counter,
so at phase *k* every register presents its *k*-th nibble on the same four wires:

![The rotating register file](docs/images/regfile_rotation.svg)

An addition is eight clocks through one 4-bit adder, the carry held in a flip-flop between them:

![A 32-bit add, four bits per clock](docs/images/nibble_add.svg)

The same add, recorded from the RTL: the phase counter, the two nibbles, the carry and the
register-file write, clock by clock.

![Recorded from the RTL: one 32-bit add through the 4-bit adder, eight phases, the carry in a flip-flop](docs/images/motion/nibble-add.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=nibble-add). With reduced motion on, it is a still of the whole window.</sub>

The adder itself, drawn as logic and lit by the same recording: the operands' nibbles, the XOR
gates that turn B into its complement for a subtract, the carry-in multiplexer, the carry
flip-flop and the write into the destination, for that add and then for 0x0000000F − 0x00000010.

![Recorded from the RTL: the core's 4-bit adder drawn as logic, lit clock by clock, through add x11, x9, x10 and then a subtract whose borrow runs through all eight nibbles](docs/images/schematic_adder.svg)

<sub>Recorded from `make -C test tour`, checked against the RTL's equations and Python's own arithmetic, and drawn by `docs/tools/adder_schematic.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/#ad-h). With reduced motion on, it is a still of the add's last nibble.</sub>

That sounds slow until you remember that instructions arrive over a 4-bit QSPI bus, at least
16 clocks per word. An 8-clock execute isn't the bottleneck. The same idea lets TinyQV (Michael
Bell) fit a RISC-V microcontroller in 2 × 2 tiles; this is an independent implementation.

### Where the area goes

| Block | Area (µm²) |
|---|---:|
| Register file (15 × 32 bits) | 11,286 |
| CPU core (decode, datapath, control) | 10,157 |
| QSPI memory controller (with power-up wake-up) | 6,226 |
| Deadline comparators (2) | 5,313 |
| Timebase + rate trim | 4,539 |
| Timing unit control | 4,383 |
| UART | 2,706 |
| Event queue | 2,529 |
| GPIO registers | 1,403 |
| Bus | 1,300 |
| Boot ROM (60-instruction UART bootloader) | 1,439 |
| Capture channels (8) | 891 |

<sub>Per-block numbers come from the hierarchical netlist (52,000 µm² total). The flattened netlist
the flow actually builds is smaller, because synthesis optimizes across block boundaries: 50,965 µm²
with Yosys 0.33 (<code>make area</code>) and 48,763 µm² in LibreLane 3.0.14's own synthesis, 44% of the
3 × 2 die. <code>src/config.json</code> sets the placement density to 50. Reproduce with <code>cd test && make area</code>.</sub>

The previous version of this chip had a conventional 32-bit core and measured 69,866 µm² —
it needed 4 × 2 tiles (560 €). The rewrite added the UART and GPIO and fits 3 × 2 (420 €).

## Memory map

| Address | Size | What |
|---|---|---|
| `0x0000_0000` | 16 MB | QSPI flash (CS0) — code and constants, executes in place |
| `0x1000_0000` | 8 MB | QSPI RAM A (CS1) |
| `0x1080_0000` | 8 MB | QSPI RAM B (CS2) |
| `0x2000_0000` | 44 B | timing unit registers, the same ones the Xpulse instructions reach (offsets in `src/tp_pkg.sv`, `SR_*`) |
| `0x3000_0000` | — | GPIO and UART registers |
| `0x4000_0000` | 240 B | boot ROM: the UART bootloader (`sw/mkboot.py`); fetch only, a load from it reads 0 |
| `0x5000_0000` to `0xF000_0000` | — | nothing: a load reads 0, a store is dropped, and a fetch reads 0, which raises ILLEGAL (`make -C test unmapped`) |

Only address bits 31:28 (which device) and 23:0 (where in it) are decoded (`src/bus/tp_bus.sv`),
so each device repeats every 16 MB inside its 256 MB slot: `0x1100_0000` is RAM A again. The
bootloader refuses a length over 8 MB (the size of RAM A) with `!` before storing a byte, so a
program can never spill into RAM B or wrap onto itself; `sw/tpload.py` also refuses such images.

**From reset to the first instruction.** The chip wakes its own flash and RAMs whatever state
they were left in, then reads the first word:

![Recorded from the RTL: reset, the six-step memory wake-up on CS0 and CS1, then the first fetch](docs/images/motion/reset.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=reset). With reduced motion on, it is a still of the whole window.</sub>

**Two fetches at the pins**, one with a full address preamble and one streamed, at SCK = clk/2:

![Recorded from the RTL: two QSPI instruction fetches, command, address, dummy and data nibbles on SD3..SD0](docs/images/motion/fetch.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=fetch). With reduced motion on, it is a still of the whole window.</sub>

**An address with nothing behind it.** A load from `0x5000_0000` is answered at once with 0;
a jump there fetches the all-zero word, which raises ILLEGAL:

![Recorded from the RTL: a load from an unmapped address reads 0, and a jump there raises ILLEGAL](docs/images/motion/unmapped.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=unmapped). With reduced motion on, it is a still of the whole window.</sub>

### GPIO and UART registers (`0x3000_0000` + offset)

| Offset | Name | Access | Meaning |
|---|---|---|---|
| `0x00` | `GPIO_OUT` | RW | value on output pins in GPIO mode |
| `0x04` | `GPIO_IN` | R | the eight input pins, synchronized |
| `0x08` | `GPIO_SEL` | RW | per pin: 1 = built-in function, 0 = GPIO (reset `0xFF`) |
| `0x0C` | `UART_DATA` | W / R | write: send a byte · read: last byte received (clears `RX_VALID` and `RX_OVERRUN`) |
| `0x10` | `UART_STAT` | R | bit 0 `TX_BUSY` · bit 1 `RX_VALID` · bit 2 `RX_OVERRUN` |
| `0x14` | `UART_DIV` | RW | clocks per bit (reset 434 = 115,200 baud at 50 MHz) |
| `0x18` | `GPIO_SET` | W | `GPIO_OUT |= value` |
| `0x1C` | `GPIO_CLR` | W | `GPIO_OUT &= ~value` |
| `0x20` | `GPIO_XOR` | W | `GPIO_OUT ^= value` |

`SET`/`CLR`/`XOR` are the RP2040's trick: changing one pin is a single store, with no
read-modify-write race against other code.

## Instruction set

**RV32E** — the full base integer set with 16 registers (`x0`–`x15`), so a stock
`riscv32-unknown-elf-gcc -march=rv32e -mabi=ilp32e` compiles for it:

| Group | Instructions |
|---|---|
| Arithmetic / logic | `ADD SUB AND OR XOR SLT SLTU` and the `-I` immediate forms, `LUI AUIPC` |
| Shifts | `SLL SRL SRA SLLI SRLI SRAI` |
| Loads / stores | `LB LH LW LBU LHU SB SH SW` |
| Control | `JAL JALR BEQ BNE BLT BGE BLTU BGEU` |
| System | `FENCE` (no-op) · `ECALL`/`EBREAK` halt the core and raise `HALT` |

**Xpulse** — eleven timing instructions on the custom-0 opcode (`0001011`), wrapped as C
functions in `sw/tiqora.h`:

| Instruction | C | What it does |
|---|---|---|
| `TIME rd` | `tp_time()` | read the 32-bit timebase |
| `TPOP rd` | `tp_pop()` | pop the oldest timestamped event (0 if empty) |
| `TSTAT rd` | `tp_stat()` | queue count, flags (bit 6 overflow and bit 7 LATE, both sticky until reset), armed channels, live pin levels |
| `TWAIT rs1` | `tp_wait(t)` | park the core until time `t` (wrap-safe) |
| `TARM rs1, rs2` | `tp_arm(t, ch)` | fire trigger `ch` exactly at tick `t` |
| `TPULSE rs1` | `tp_pulse(mask)` | fire the triggers in `mask` now |
| `TMARK rd, rs1` | `tp_mark(tag)` | queue a software event; returns its timestamp |
| `TADJ rs1` | `tp_adj(d)` | step the timebase by a signed amount |
| `TRATE rs1` | `tp_rate(r)` | trim the timebase rate (clock discipline) |
| `TCFG rs1` | `tp_cfg(c)` | enable capture channels and pick edges |
| `TPW rs1` | `tp_pw(n)` | set trigger pulse width in clocks |

Not implemented, by design: interrupts, CSRs, compressed instructions, misaligned-access
traps. An illegal instruction is skipped and latches the `ILLEGAL` pin.

Both of those, recorded: an illegal word raises `ILLEGAL`, then three pin edges arrive at a
two-deep queue, two are popped in order with exact timestamps and the third raises `OVF`:

![Recorded from the RTL: an illegal instruction raises ILLEGAL; three edges into a two-deep queue, two popped by TPOP, OVF on the third](docs/images/motion/capture.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=capture). With reduced motion on, it is a still of the whole window.</sub>

**CPU, GPU and TPU modes** (FPGA and full-chip builds only, not the Tiny Tapeout tile).
`MSET` switches the core between CPU mode, a GPU mode with eight byte-lane pixel
instructions on custom-2, and a TPU mode with an int8 dot-product accumulator on custom-3.
An instruction used outside its mode traps like any illegal instruction. Encodings, cost
and evidence: [docs/MODES.md](docs/MODES.md). From C: `sw/tiqora_modes.h`.

**Watchdog, PWM and SPI** (general builds only, not the Tiny Tapeout tile; `TIQORA_PERIPH_PLUS`).
A watchdog that resets the chip unless software kicks it in time, two pulse-width
modulation (PWM) channels with 16-bit period and duty that can take the place of any
output pin's function, and a hardware SPI (serial peripheral interface) master, all four
modes, up to 25 MHz, on any output pins. Registers, cost and evidence: [docs/PERIPH.md](docs/PERIPH.md).
From C: `sw/tp_periph_plus.h`. What could come next, with measured costs:
[docs/ROADMAP.md](docs/ROADMAP.md).

## Try it today, on the simulated chip

No board and no silicon needed. The simulator runs the real RTL — the same design that gets
fabricated — booting from a model of the QSPI flash exactly as the chip will:

```bash
cd tiqora-skywater130/test
python -m pip install ziglang pyelftools          # a C compiler, no cross-toolchain needed
make run PROG=../sw/examples/hello.c
```

```
--- Tiqora (simulated RTL, 50 MHz) ---
Hello from Tiqora!
tick 1: deadline t0+100000, woke 16 clocks after
tick 2: deadline t0+200000, woke 16 clocks after
tick 3: deadline t0+300000, woke 16 clocks after
...
```

Two different things are deterministic here, and they are worth keeping apart:

- **The trigger pin is exact.** A deadline armed with `tp_arm` drives its pin on the programmed
  tick, whatever the CPU is doing (checked at the pin by `make soc`). Exact relative to the
  supplied clock; oscillator error and pad delay are separate.
- **Software resumes within a fixed window.** After `tp_wait`, the next instruction runs 10 to 17
  clocks after the deadline. The spread is not noise: every instruction starts on phase 0 of the
  register file's 8-clock rotation, so the delay depends on which phase the deadline falls on.
  For deadlines on the same phase, as in this demo, it repeats exactly. `make latency` measures
  all eight phases and checks the bound.

![Deadlines and trigger edges: the trigger pin lands on the deadline tick](docs/images/deterministic_timing.svg)

The software side, measured by `make latency` (`docs/tools/latency_wave.py`;
the target fails if the per-deadline lines ever differ from
`docs/images/latency_trace.txt`). Each phase gives the same latency both
times, and deadline plus latency always lands on the same phase:

![TWAIT wake latency by the deadline's phase](docs/images/latency_wave.svg)

And recorded, not drawn: `TIME`, `TARM` and `TWAIT`, then `TRIG0` rising on the armed tick
while a UART byte goes out on its own.

![Recorded from the RTL: TIME, TARM and TWAIT, then TRIG0 rises on exactly the armed tick](docs/images/motion/deadline.svg)

<sub>Recorded from `make -C test tour` and drawn by `docs/tools/motion.py`. [Step through it](https://normansrule.github.io/tiqora-skywater130/tours.html#seq=deadline). With reduced motion on, it is a still of the whole window.</sub>

**And inside the timing unit, the logic itself.** The same recording, one level down: deadline
channel 0 of `src/sync/sync_compare.sv` drawn as gates and registers, every wire lit by the value
the testbench read inside the RTL on that clock. The channel stores the deadline minus one, a
subtractor compares it with the timebase every clock, and `fire` rises one clock early because the
pin comes out of a register: so the pin rises on the deadline itself.

![Recorded from the RTL: deadline channel 0 drawn as logic, lit clock by clock, from arming to the trigger pin rising on exactly the deadline tick](docs/images/schematic_deadline.svg)

<sub>Probed inside `sync_compare` by `test/tb_tour.sv` during `make -C test tour`; `docs/tools/schematic.py` checks every clock against the RTL's equations before drawing it. [Step through it on the website](https://normansrule.github.io/tiqora-skywater130/#sc-h): play, pause, or use the arrow keys.</sub>

**A deadline, step by step**, as the same recording tells it:

<!-- steps:begin (generated by docs/tools/cards.py from docs/site/data/schematic.json; do not edit) -->

| Step | Tick | What the recording shows |
|---|---:|---|
| **Arm** | 392 | Channel 0 is armed for tick 544 by TARM, or a write to CMP0: arm_time carries it and arm_we is high. The -1 makes 543, and the multiplexer steers it into the deadline register at this clock edge. reached is already 1, against the register's reset value, but armed is 0, so the AND gate holds fire low. |
| **Count** | 393 | The register holds 543 and armed is 1. now - (deadline - 1) = -150: negative, so reached is 0. From here the same subtraction runs on every clock, and nothing outside the timing unit takes part. |
| **Reached** | 543 | now = 543 = deadline - 1. The difference is 0, so reached rises, and with armed at 1 the AND gate raises fire. Nothing has moved yet: fire is a wire, and the clock edge has not come. |
| **Fire** | 544 | The clock edge. The counter loads pw = 8 and armed clears. The counter is not zero, so TRIG0 on uo_out[0] goes high on this clock, when now = 544: the deadline exactly, 0 ticks late. |
| **Pulse ends** | 552 | The counter reaches 0 and TRIG0 falls: a pulse of exactly 8 clocks. reached stays 1, since the deadline is now in the past, but armed is 0, so nothing fires again. |

<!-- steps:end -->

Point `PROG=` at any C file of your own.

**Speed, measured** (RTL simulation at 50 MHz, `make run PROG=... RUNARGS=+PROFILE`):

| Program | v19 | v20 | |
|---|---:|---:|---|
| Straight-line ALU code (`bench_alu.c`) | 32.2 clocks/instr | **18.3** | 1.76× |
| Sort + checksum + CRC-32 (`bench_kernel.c`) | 50.2 | **40.3** | 1.24× |
| The C self-test, from flash | 406,049 clocks | **337,417** | 1.20× |

v20 starts fetching the next instruction while the current one executes, for every instruction
that cannot change the flow or use the bus (63% of a typical stream). The word is held in the
QSPI controller's own receive register until the core is ready, so the speedup costs one
flip-flop, one 30-bit address mux and about 1.7% more logic. Two thirds of the remaining time is
still the QSPI bus: loads, stores and taken branches each restart a memory transaction.

Printing a line with three numbers costs about 30,000 clocks, so `tp_io.h`'s `uart_putu` avoids
division entirely — the core has no hardware divider, and the usual `v % 10, v / 10` loop would
cost tens of thousands of clocks per number.

## Run it on an FPGA today: Digilent Basys 3

The same RTL runs on a [Digilent Basys 3](fpga/basys3/README.md) (Artix-7) with nothing else
attached. The QSPI flash and RAMs are emulated in block RAM, following the same datasheet rules as
the real chips, and the board's own USB port is Tiqora's serial port, so you load C programs
with the bootloader exactly as on the chip:

```bash
cd fpga/basys3
make sim          # simulate the whole board first: five runs, all checked
make bit && make prog                 # Vivado: build and load
```

On a new board, qualify it first: load `build/qualify/tiqora_basys3_qualify.bit` (from
`make bit-open-qualify`, no Vivado needed) and run `python3 qualify.py -p PORT`. It checks C start-up,
external RAM, the event queue, a deadline train and the board clock against the transcript the
simulation is held to, and writes `qualify_report.md`
([how](fpga/basys3/README.md#qualify-your-board-in-one-command)).

Then a terminal at 115,200 baud shows the demo: buttons timestamped to the 20 ns tick, LED 0
blinking from the timebase, and an echo. With the real QSPI Pmod on port JA, `make bit PMOD=1`
tests the actual memory chips. Full guide: [fpga/basys3/README.md](fpga/basys3/README.md).

![A simulated Basys 3 running the demo program: button presses are timestamped in the terminal, LED 0 blinks from the timebase, and a typed key comes back](docs/images/explorer/fpga.gif)

<sub>**Simulated, not a real board.** `make -C fpga/basys3 record` runs the demo on the whole board
design in Icarus Verilog, with the UART and the blink sped up so it fits in a short run;
`fpga/basys3/rec_basys3.sv` writes down the LEDs, the 7-segment display, the buttons and the
serial port, and `docs/tools/fpga_media.py` draws them. Nothing has run on a real Basys 3 yet.
[Still image](docs/images/explorer/fpga.png) for readers with motion turned off.</sub>

## Using it

**Hardware:** a Tiny Tapeout demo board and the Tiny Tapeout QSPI Pmod on the bidirectional
Pmod header.

1. **Flash your program** into the Pmod with the
   [Tiny Tapeout Flasher](https://github.com/TinyTapeout/tinytapeout-flasher) while the design
   is held in reset — the chip releases the Pmod pins for exactly this.
2. **Select** `tt_um_normansrule_tiqora` on the demo board. `ui_in[2:0]` set the QSPI read
   latency while reset is held (0 works for the Pmod at 50 MHz in simulation; raise it if
   reads come back shifted).
3. **Release reset.** The heartbeat on `uo_out[7]` starts blinking, and the program runs from
   flash address 0.
4. **Talk to it:** `uo_out[4]`/`ui_in[3]` are wired to the RP2040's UART, 115,200 baud by default.

A minimal program (see `sw/mkhello.py` for the exact instruction stream the tests run):

```c
#include "tiqora.h"
#define PERIPH ((volatile uint32_t *)0x30000000)
#ifndef ONE_SECOND
#define ONE_SECOND 50000000u                // timebase ticks per second at 50 MHz
#endif
void uart_putc(char c) { while (PERIPH[4] & 1) { } PERIPH[3] = c; }   // UART_STAT, UART_DATA
int main(void) {
    // GPIO_SEL: 1 = the pin keeps its built-in function, 0 = it becomes GPIO.
    // Keep UART TX (uo_out[4]) and TRIG0 (uo_out[0]); uo_out[7] becomes a GPIO.
    PERIPH[2] = (1u << 4) | (1u << 0);
    for (const char *s = "Hi Tiqora\n"; *s; s++) uart_putc(*s);
    uint32_t t = tp_time() + ONE_SECOND;    // one second from now
    tp_arm(t, 0);                           // TRIG0 fires on that exact tick
    tp_wait(t);
    PERIPH[8] = 0x80;                       // GPIO_XOR: toggle uo_out[7], now a GPIO
    return 0;
}
```

### Write C for it

Any RV32E C compiler works. If you don't have a RISC-V toolchain installed, the Clang inside
the `ziglang` pip package does the job, and it's what this repository's own tests use:

```bash
pip install ziglang pyelftools pyserial
cd sw
make TOOLCHAIN=zig            # camera_sync.bin, for flash
make TOOLCHAIN=zig RAM=1      # the same program linked for RAM, for the bootloader
```

(With a GNU toolchain, drop `TOOLCHAIN=zig`.) Include `tiqora.h` for the timing
instructions and `tp_io.h` for the UART and GPIO (`uart_puts`, `uart_putu`, `GPIO_OUT`, ...).
`sw/lib/rt.c` supplies the multiply and divide routines the compiler calls, since the core
has no hardware multiplier.

Two more libraries cover what you reach for first on any microcontroller:

- **`tp_printf.h`**: `tp_printf("t=%u id=%08x\n", t, id)` — `%d %i %u %x %X %c %s %%` with
  widths and zero padding, checked character for character against Python's `%` formatting.
  It prints numbers without dividing, so it stays fast on a core with no divider.
- **`tp_spi.h`**: an SPI master in software on the GPIO pins (mode 0, about 100 kHz at 50 MHz),
  for sensors, flash chips and small displays. Tiqora spends its silicon on the core and the
  timing unit instead of SPI hardware; the RP2040-style `GPIO_SET`/`GPIO_CLR` registers make
  a software SPI short and race-free. Tested against a simulated W25Q128 flash, whose JEDEC ID
  it reads correctly (`sw/examples/spi_flash_id.c`).
- **`tp_apps.h`**: two timing jobs ready to call. `tp_pulse_train(ch, start, period, high, n)`
  drives n pulses on a trigger pin with every edge on its programmed tick (PWM, stepper steps,
  camera strobes) and returns 0 if any fired late. `tp_measure_wave(ch, n, timeout, buf, &w)`
  measures n periods of a square wave on any input pin from hardware timestamps: period, high
  time and period spread, so frequency and duty cycle to the clock tick. Limits, measured with
  `make apps` (2026-12-08): a pulse train keeps every edge on time down to a 143-tick period
  (`TP_TRAIN_MIN_PERIOD` is 200), the meter keeps up with edges 335 ticks apart
  (`TP_WAVE_MIN_HALF` is 400, a 62.5 kHz square wave at 50 MHz) and reports a lost edge, never a
  wrong frequency, when the wave is faster. Header only: no logic added to the chip.

Every build is checked by `sw/rv32e_check.py`, which decodes each instruction and refuses
anything Tiqora doesn't implement — a multiply, a CSR access, a compressed instruction, a
register above x15 — so a wrong compiler flag fails at build time, not on the board.

`sw/examples/c_selftest.c` is the proof it all works: initialized and zeroed globals, strings in
flash, recursion on the stack, software multiply and divide, function pointers and a timed
`tp_wait`. The testbench runs it from flash and again over the UART bootloader, and checks every
character it prints.

### Program it through the demo board's USB-C port

No adapter needed: `sw/demoboard/tpboot.py` runs on the demo board and becomes the serial cable.
It clocks Tiqora at 4.17 MHz so the chip's UART lands at 9600 baud without changing
anything on the chip, holds the boot pin, sends your program and shows what it prints:

```bash
pip install mpremote
mpremote cp sw/demoboard/tpboot.py :tpboot.py && mpremote cp app.bin :app.bin
mpremote exec "import tpboot; tpboot.load('app.bin')"
```

Its protocol and bit timing are tested on a PC against a simulated chip with timing jitter, clock
error and counter wrap-around. **[docs/BRINGUP.md](docs/BRINGUP.md)** walks through a real board
from first power-up, including what each status pin means when something's wrong.

### Program it over USB serial — no flasher

Tiqora has a boot ROM, the way an RP2040 does. **Hold `ui_in[7]` high while you release
reset** and, instead of running flash, the chip runs a 60-instruction bootloader that takes a
program over the UART:

```
chip → PC   TP>                               ready
PC → chip   length (4 bytes, little endian), the program, then its check word (4 bytes)
chip → PC   checksum byte, then K              verified
            the program runs from RAM at 0x1000_0000
chip → PC   ? then TP> again                   check word wrong: the image arrived corrupted, nothing runs
chip → PC   ! then TP> again                   length over 8 MB (RAM A): refused, nothing stored
```

The check word is Fletcher-style: the sum of the bytes in the low half and the sum of the
running sums in the high half, both mod 2^16. A plain byte sum misses two bytes swapped; the
running sums weight each byte by its position, so they do not. The ROM compares it before
jumping, so a corrupted load never runs.

On the PC side, `sw/tpload.py` does all of it (it only needs `pyserial`):

```bash
cd sw && make TOOLCHAIN=zig RAM=1                  # camera_sync.bin, linked for RAM
python3 tpload.py -p /dev/ttyUSB0 camera_sync.bin --monitor
```

Any 3.3 V USB-to-UART bridge works: its TX to `ui_in[3]`, its RX to `uo_out[4]`, and ground.
A program loaded this way runs from RAM and is gone at power-off; to keep one permanently,
put it in flash with the Tiny Tapeout flasher. Code can also jump to `0x4000_0000` at any time to
re-enter the bootloader, like `reset_usb_boot()` on an RP2040.

### Honest comparison with an RP2040

| | Tiqora | RP2040 |
|---|---|---|
| Cores | 1 × RV32E, nibble-serial | 2 × Cortex-M0+ |
| Speed | 1.2–2.7 million instructions/s at 50 MHz (measured) | ~133 MHz, ~1 instruction/clock |
| Memory | 16 MB flash + 16 MB RAM (external, QSPI) | 264 KB SRAM + external flash |
| I/O | 8 in, 8 out, UART | 30 GPIO, USB, ADC, SPI, I2C, PWM, PIO |
| Hardware timestamping | 20 ns, 8 channels, queued | — (software or PIO) |
| Cycle-exact deadline outputs | yes, 2 | via PIO |
| You designed the silicon | **yes** | no |

Tiqora is not a replacement for an RP2040. It is a working RISC-V microcontroller you can
read every line of, down to the transistors, with a timing unit most microcontrollers don't have.

## Verification

**Every command to test everything is in [docs/TESTING.md](docs/TESTING.md).**

| Test | What it proves | Checks |
|---|---|---:|
| `make isa` | every RV32E base instruction, vs. Python-computed results | 57 |
| `make isarand` | 8 random 300-instruction RV32E programs (`sw/mkrandisa.py`) vs. its own Python instruction-set simulator: every register, 32 scratch words and about 120 intermediate results per program | 8 seeds, ~170 each |
| `make unit` | timing unit blocks, rotating register file, UART, GPIO | 52 |
| `make stress` | 8 simultaneous captures, queue overflow, 2³² rollover, sticky LATE bit | 26 |
| `make xpulse` | all eleven Xpulse instructions | 15 |
| `make soc` | boots, arms a deadline, trigger lands on the exact tick | 12 |
| `make wrap` | `TWAIT` held correctly across the timebase rollover | 10 |
| `make boot` | UART bootloader: a program sent over serial lands in RAM and runs, lengths over 8 MB are refused, a corrupted image (two bytes swapped) is refused before it runs, and a warm entry with hostile registers | 20 |
| `make wake` | the chip wakes the flash and RAM itself, from cold, warm and pre-set states | 14 |
| `make c` | Clang-compiled C, run from flash and over the UART bootloader, output checked | 12 |
| `make mcu` | the chip as a microcontroller: C from flash talks to a host over the UART both ways, reads and drives pins, fires a trigger on an exact tick, timestamps an input edge, uses RAM | 16 |
| `make apps` | `sw/tp_apps.h` at the pins: a 1,000-tick wave measured to the tick (period, 30% duty, zero spread), 16-pulse trains on exact ticks at 600 ticks and at the documented minimum, a too-short train reported late, a too-fast wave reported as a lost edge | 20 |
| `make reset` | a one-clock reset in the middle of work (a UART byte, a flash stream, a RAM write, an armed deadline, a trigger pulse, a queued event): pins back at power-up values, timing unit cleared, the chip boots again, then a full run | 45 |
| `make act` | **the official RISC-V architecture tests** (riscv-arch-test, RV32E): signatures vs the golden model, run from RAM | **37 / 37** (main 3684851, 2026-10-27) |
| `make bridge` | the demo-board bridge vs a simulated chip: jitter, ±2% clock error, counter wrap, the check word | 12 |
| `make -C ../fpga/basys3 sim` | the whole Basys 3 design at 100 MHz: C from emulated flash, the bootloader over USB serial, the button demo, the CPU/GPU/TPU program, the board qualification program driven as `qualify.py` drives a board | 33 |
| `make basys3-qualify` | `qualify.py` against a simulated board, good and broken in seven ways, then `make sim-qualify` (capture on BTNL, and BTNC pressed mid-qualification) | 8 + 15 (v27, 2026-12-18) |
| `make printf` | `tp_printf` against Python's `%` formatting, 23 cases | 23 |
| `make spi` | software SPI reads a simulated W25Q128's JEDEC ID | 2 |
| `make readme` | this README's minimal program, compiled verbatim, from flash and RAM: one 8-tick pulse at the TRIG0 pin, the greeting, the GPIO toggle | 10 |
| `make latency` | software resumes 10–17 clocks after a `TWAIT` deadline, for deadlines on all 8 rotation phases | 1 |
| `make adjust` | a time step neither skips nor repeats a deadline (fires at the step; a broken equality comparator fails it) | 3 |
| `make shared` | the timing unit, its reference model and the in-chip trace tap are byte-identical to Tiqora-Serial's (SHA-256 manifest in both repositories) | 8 files |
| `make modes` | the CPU / GPU / TPU modes build (`TIQORA_MODES`, not in the tile): every GPU and TPU instruction against `sw/modes_model.py`, wrong-mode traps, switch latency ([docs/MODES.md](docs/MODES.md)) | 230 |
| `make periph` | the watchdog, PWM and SPI build (`TIQORA_PERIPH_PLUS`, not in the tile): a C program from flash runs directed and random PWM steps, SPI transfers in all four modes against a slave in the bench, kicks then starves the watchdog, then feeds it a wrong key; `sw/periph_model.py` predicts every driven pin on every clock, every load from the new registers and both resets ([docs/PERIPH.md](docs/PERIPH.md)) | 37 + 1,363,078 pin values and 71 loads (v33-periph-target, SEED=1) |
| `make syncref` | the timing unit against a Python reference model, every output on every clock, 60,000 random clocks in each of three builds, and no pin event lost without overflow (two bugs it found are fixed, [docs/TESTING.md](docs/TESTING.md)) | 4 |
| `make syncdiff` | the same model on the timing unit inside the whole chip, driven by the CPU in four end-to-end benches (xpulse, mcu, wake, soc), every output on every clock; Tiqora-Serial runs it on its UART front end | 4 |
| `make equiv` | formal proofs (Yosys SAT, k-induction, and equiv_induct for the operand select) that the timing unit's three speed rewrites, the timebase carry look-ahead, the stored deadline − 1 and the late operand select, behave exactly like the plain versions they replaced; 3 mutants each caught | proven (Yosys 0.70, branch timing-speed-2, 2026-11-02); needs a native Yosys, so not part of `make sim` |
| Tiny Tapeout pre-flight | CI's own project checker (TinyTapeout/tt-gds-action/precheck) on the routed 3x2 layout | passes (main 3684851, GitHub run 40431523830) |
| `make timing` | critical-path estimate from real sky130 cell delays | 8.98 ns / 20 ns at the slow corner, 4.68 ns typical, estimate before wires (branch timing-speed-2 6966205, 2026-11-02) |
| `make` (cocotb) | from the pins only: firmware printing over the UART, the boot strap | 6 |
| `make gl` | the same cocotb tests on a netlist synthesized to sky130 cells (`make GATES=yes` on the post-layout one) | 6 + 1 skipped (v27, Yosys 0.33, 2026-12-18) |
| `tpload.py selftest` | the PC-side loader: framing, check word, error cases | 13 |
| `make lint` | Verilator `-Wall`, no waivers | clean |
| `make coverage` | every `make sim` bench rebuilt with Verilator 5.020: each must pass there too (or print what it prints under Icarus), and line and toggle coverage of `src/` must stay at the measured floor ([docs/TESTING.md](docs/TESTING.md)) | 99.0% line, 83.5% toggle |

Tiqora was cross-checked against the RISC-V conformance suite and against TinyQV, the
closest silicon-proven design; [docs/REFERENCES.md](docs/REFERENCES.md) lists what matched and
what changed. One item stands out: TinyQV avoids the RAM's 8 µs refresh rule by never running
code from RAM, while Tiqora deliberately does (for the bootloader), so the RAM model now
enforces the datasheet's chip-select timing and every test that runs code from RAM checks it.

The memory models are strict: like the real chips, they ignore fast transactions until they
have been woken up properly. An earlier version of the models was forgiving, and hid the fact
that the chip never woke its memories — it simulated perfectly and would not have run a single
instruction on a real board. Making the models strict exposed that, and the wake-up sequence
fixed it.

Compiling real C for the first time found two more bugs that no hand-assembled test could:
the flash linker script put initialized globals in RAM with no copy stored in flash, and the
start-up code never copied them. Any program with `int x = 5;` at file scope would have been
broken on the board. Both are fixed, and putting the bug back makes `make c` fail loudly: the
program prints `data 1` instead of `data 42`, then calls a function pointer that was never
initialized and restarts itself forever.

The tests were checked against themselves: six deliberate bugs were injected (a register-file
nibble mis-write, UART sampling at the bit edge, `GPIO_CLR` acting as toggle, signed compares
treated as unsigned, arithmetic shifts losing the sign, a dropped carry between nibbles), and
the suite caught every one. One test was too weak to catch the `GPIO_CLR` bug at first; it was
strengthened.

## Design

The explorer site is meant to read like a logic analyser's capture, kept calm enough for long
reading. We call the direction **Scope**.

- **Time runs left to right.** A thin cycle ruler under the header marks each section as a tick
  and follows your place on the page. Recorded traces are amber; the cursor that marks "now",
  links and focus rings are one cool probe blue. Light mode is the capture printed on paper;
  dark mode is the instrument's screen.
- **Readable first.** Body text is Atkinson Hyperlegible Next and values are Atkinson
  Hyperlegible Mono, both drawn so that 0/O and 1/l/I never get confused on pages full of
  `0x0000012B`. Headings use Barlow Semi Condensed, the lettering of an instrument's front
  panel. Lines stay around 56 characters. All three fonts are SIL Open Font License files
  inlined into the pages.
- **Colour never carries meaning alone.** Every evidence label has a word and a drawn shape,
  every signal row and block has its name, and the block colours were checked for
  colour-vision deficiency in both themes.
- **Motion is physical and quiet.** The tour cursor, the deadline lab and the register ring move
  on a critically damped spring: they arrive quickly and settle without bouncing, and you can
  interrupt them. Buttons give a 0.97 press. With reduced motion turned on, everything jumps
  straight to its end state.
- **The zoom is drawn the way [Visual 6502](http://www.visual6502.org/) draws a die**: every
  layer as translucent colour on black, so a transistor shows where red polysilicon crosses
  yellow diffusion. The cells and their geometry are Tiqora's real sky130 cells
  (`docs/tools/die_map.py`); their positions come from a row packer, not a placer, and the page
  says so at every zoom level. No Visual 6502 code or data is used, only the idea of the view.
  As you scroll the stage stays still and the camera follows on a spring; with reduced motion it
  becomes four still views with buttons.
- **The overview opens like a product page.** The name, then the tile of real cells lying tilted
  in perspective; as you scroll the copy lifts away and the tile settles flat, straight into the
  zoom. Then four big numbers, each with how it was obtained. Scroll sets the target and the
  same spring follows it; with reduced motion the tile simply rests flat.
- **The Basys 3 board is a recording too, and it plays live.** On the overview you can play or
  drag through the recorded run (`docs/site/lib/board.js`); the README shows the same run as an
  animation. It looks like the board (green board, red 7-segment digits, green LEDs at their real
  duty cycle) but every frame comes from a simulation, and its corner says *Simulated board, not
  a real one*.
- **Honest about where numbers come from.** Labs say *computed* and link to the recording they
  are derived from; the zoom says *illustrative* where it is; nothing is drawn by hand.

Every page works without JavaScript as plain text, keeps its keyboard controls, and has no
horizontal scroll at phone width.

## Repository

```
src/core/      tp_ncore.sv (the CPU), tp_nregfile.sv (rotating register file)
src/sync/      timebase, capture, event queue, deadline comparators, Xpulse port
src/periph/    tp_uart.sv, tp_periph.sv (GPIO + UART registers)
src/boot/      tp_bootrom.sv, generated by sw/mkboot.py
src/bus/       address decode, QSPI controller
src/tp_soc.sv  the microcontroller;  tt_um_normansrule_tiqora.sv  pin wrapper
src/config.json  hardening configuration
sw/demoboard/  tpboot.py: program Tiqora through the demo board's USB-C port
sw/            tiqora.h (timing), tp_io.h (UART/GPIO), tp_printf.h, tp_spi.h, tp_apps.h, crt0.S, link.ld, link_ram.ld,
               lib/rt.c, rv32e_check.py, tpload.py (UART loader), examples/, program generators
test/          every testbench above
fpga/basys3/   the Digilent Basys 3 build; rec_basys3.sv records a simulated run (make record)
docs/site/     the explorer site: pages/ (templates), lib/ (shared styles, scripts and fonts),
               data/ (atlas, tours, die map), and the built pages next to them
docs/atlas/    hand-written notes the atlas adds to what it reads from the RTL
docs/fpga/     the recorded Basys 3 run behind the board animation
docs/tools/    atlas.py, traces.py, die_map.py, build_site.py, check_site.py, readme_media.py,
               motion.py, site_shots.py, fpga_media.py, tt_floorplan.py: the site and its README pictures;
               layout_preview.py, figures.py, build_explorer.py: the other images
syn/           synthesis and area scripts
.github/       Tiny Tapeout CI: gds (hardening, pre-flight, gate-level test), test, docs, fpga;
               pages (publishes docs/site to GitHub Pages)
```

Sister project: [tinytapeout-tiqora](https://github.com/Normansrule/tinytapeout-tiqora)
— the same timing unit with no CPU, controlled over USB serial, in 1 × 2 tiles (140 €).

## Maintainer

Maintained by [@Normansrule](https://github.com/Normansrule); see [MAINTAINERS.md](MAINTAINERS.md).

Apache 2.0 licensed. Credits: the nibble-serial approach follows TinyQV by Michael Bell;
the sky130 PDK is by SkyWater and Google; fabrication via Tiny Tapeout.
