# Manufacturing facts

What Tiqora needs to be made, and where each number comes from. Every row names its source: a
file you can open, a command you can run, or a GitHub run. "Measured" means a tool reported it
for this design; "spec" means the foundry or Tiny Tapeout states it; "estimate" means it was
calculated, not measured. No chip exists yet.

Run used for the measured rows: GitHub `gds` run 50600021640, branch `v29-slew` at
c09e59f (the v29 RTL), Tiny Tapeout `tt-gds-action@ttsky26d`, LibreLane 3.0.14, 2026-12-20. It prints
the flow's `final/metrics.json` and the `syn/signoff_audit.py` result (7/7 gates) to its log.

## The chip at a glance

| Fact | Value | Kind | Source |
|---|---|---|---|
| Process | SkyWater SKY130, 130 nm CMOS | spec | [skywater-pdk.readthedocs.io](https://skywater-pdk.readthedocs.io/) |
| PDK build | sky130A from open_pdks commit `8afc8346a57fe1ab7934ba5a6056ea8b43078e71` | measured | the run's log loads `~/.ciel/ciel/sky130/versions/8afc8346…/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef` |
| Flow | LibreLane 3.0.14 | spec | `librelane-version` default in [tt-gds-action `action.yml`](https://github.com/TinyTapeout/tt-gds-action/blob/ttsky26d/action.yml) at tag `ttsky26d` |
| Standard cells | `sky130_fd_sc_hd` (high density), minus `src/synth_exclude.cells` and `src/pnr_exclude.cells` | measured | `src/config.json` |
| Hard macros, SRAM, analog | none: all logic and all 480 register-file bits are standard cells | measured | `design__instance__area__macros: 0`, `…__padcells: 0` in the run's metrics |
| Tiles | 3 × 2 | spec | `info.yaml` (`tiles: "3x2"`) |
| Die area (this design) | **508.76 × 225.76 µm = 114,858 µm²** | spec + measured | Tiny Tapeout [`tech/sky130A/tile_sizes.yaml`](https://github.com/TinyTapeout/tt-support-tools/blob/main/tech/sky130A/tile_sizes.yaml) `3x2: "0 0 508.76 225.76"`; the run's `design__die__bbox` `0.0 0.0 508.76 225.76` |
| One tile | 161.00 × 111.52 µm | spec | same file, `1x1: "0 0 161.00 111.52"` |
| Core area / utilisation | 110,874 µm², 72.3% filled with logic | measured | `design__core__area`, `design__instance__utilization` |
| Standard cells placed | 10,139 (1,225 flip-flops, 2,606 timing-repair buffers, 159 clock buffers), plus 9,822 fill | measured | `design__instance__count__stdcell`, `…class:sequential_cell`, `…class:fill_cell` |
| Package (whole chip) | 64-pin QFN, shared by every project on the shuttle | spec | [tt-support-tools `docs/PINOUT.md`](https://github.com/TinyTapeout/tt-support-tools/blob/main/docs/PINOUT.md): "The chip is packaged in a 64-pin QFN package"; [tinytapeout.com/specs/clock](https://tinytapeout.com/specs/clock/) "pin number 37 in the QFN-64 chip package" |

## On the chip, in millimetres

Where this design sits on the shared Tiny Tapeout die, drawn to scale by
`python3 docs/tools/tt_floorplan.py` (the README and the site's physical page show it). Every
number below comes from a file at a pinned commit, recorded in `docs/tools/tt_chip.json`
(`--refresh` rebuilds it from checkouts of the four repositories), and `make docs` checks that
they agree with each other.

| Fact | Value | Kind | Source |
|---|---|---|---|
| Package | QFN-64, 9.00 × 9.00 mm body, 0.5 mm pin pitch, 7.65 mm exposed pad | spec | TinyTapeout/breakout-pcb `4b6545f`, footprint `QFN-64-1EP_9x9mm_P0.5mm_EP7.65x7.65mm` |
| Whole die | **3.588 × 5.188 mm = 18.61 mm²** | measured from the layout | efabless/caravel `27cbe49` `mag/caravel_openframe.mag`: `FIXED_BBOX 0 0 717600 1037600` at 0.005 µm per unit (Magic, `magscale 1 2`) |
| Pad ring | 44 GPIO pads (`sky130_ef_io__gpiov2_pad`), 18 power and ground pads, 4 corner cells, 1 reset pad | measured from the layout | same commit, `mag/chip_io_openframe.mag` |
| User area | **3.16663 × 4.76663 mm**, 210.685 µm in from every die edge | measured from the layout | `openframe_project_wrapper` placed at `transform 1 0 42137 0 1 42137` in `caravel_openframe.mag`; size from efabless/openframe_user_project `21c2e20` `lef/openframe_project_wrapper.lef` (`SIZE 3166.630 BY 4766.630`), the same as tt-multiplexer's `die` in `cfg/sky130.yaml` |
| Tile grid | 16 columns × 32 rows, 480 tile slots (two branches kept for analog); tiles 161.00 × 111.52 µm on a 173.88 µm pitch, each with a 9.20 µm power switch; a 54.40 µm multiplexer row between the two tile rows of each branch; rows that meet are 2.72 µm apart | computed from spec | TinyTapeout/tt-multiplexer `885086c` `cfg/sky130.yaml`, with the arithmetic of `py/tt/layout.py` `global_layout()` redone in `tt_floorplan.py`; `make docs` checks the result against all 12 sizes in tt-support-tools `8f7b506` `tech/sky130A/tile_sizes.yaml` |
| This design on it | 3 × 2 tiles, 508.76 × 225.76 µm, 0.76% of the user area, 0.62% of the die | measured | `design__die__bbox`, GitHub run 44119238814 |
| Position on the die | assigned by Tiny Tapeout when the shuttle closes | open | the drawing shows an example slot |
| Die position in the package | not published | open | the drawing centres it |

That Tiny Tapeout's sky130 chips use this pad ring: tt-support-tools `shuttle.py` names
`openframe_project_wrapper` as the top-level macro, and the QFN-64 symbol in breakout-pcb is
`Openframe_QFN_TT06_REV2`.

## Inputs and outputs

| Fact | Value | Kind | Source |
|---|---|---|---|
| User pins | 26: `clk`, `rst_n`, 8 `ui_in`, 8 `uo_out`, 8 bidirectional `uio` | spec | [tinytapeout.com/specs/gpio](https://tinytapeout.com/specs/gpio/) |
| Ports on this tile | 45: those 26 plus `ena`, the `uio` split into in/out/enable (24), and `VPWR`, `VGND` | measured | `design__io: 45` |
| Pins Tiqora uses | all 24 general-purpose pins, plus `clk` and `rst_n` (see [Pin audit](#pin-audit)) | measured | `info.yaml`, `src/tt_um_normansrule_tiqora.sv` |
| Pad cell | `sky130_ef_io__gpiov2_pad`, a wrapper of `sky130_fd_io__top_gpiov2` | spec | [tinytapeout.com/specs/gpio](https://tinytapeout.com/specs/gpio/): "The chip uses the sky130_ef_io_gpiov2_pad macro for the I/O pads" |
| **IO cell size (pitch when abutted)** | **80.000 µm wide × 197.965 µm deep** (`sky130_ef_io__gpiov2_pad`); the bare `sky130_fd_io__top_gpiov2` is 80 × 200 µm | measured from the PDK's LEF | commands below |
| Pad pitch of the finished chip | **205.40 to 445.00 µm** centre to centre between neighbouring pads (GPIO, power or reset); along the right edge 215.53 to 227.99 µm. Pads do not abut: bus slices fill the gaps | measured from the layout | the openframe pad ring Tiny Tapeout's sky130 chips use, efabless/caravel `mag/chip_io_openframe.mag` at `27cbe49`; `python3 docs/tools/tt_floorplan.py --facts`. See [On the chip, in millimetres](#on-the-chip-in-millimetres) |
| Pin pitch on the tile edge | 2.76 µm, pins 0.30 × 1.00 µm on metal 4, along the top edge | spec + measured | template DEF, command below; the run's log ("Wrote pin ui_in[0] at layer met4 at (138310, 224760, …)") |
| Pad speed limits | inputs up to 66 MHz, outputs up to 33 MHz, 4 mA drive, ~20 ns round trip | spec (measured by Tiny Tapeout on TT3.5) | [tinytapeout.com/specs/gpio](https://tinytapeout.com/specs/gpio/) |
| Tiqora against those limits | `clk` 50 MHz (≤ 66), fastest output QSPI SCK = clk/2 = 25 MHz (≤ 33), UART 115,200 baud by default | spec of this design | `info.yaml` `clock_hz`, `src/bus/qspi_ctrl.sv`, `src/periph/tp_uart.sv` |

### Where the IO cell pitch comes from

The pad cell is a library cell; its outline in the LEF file is the pitch it occupies when pads
are placed side by side. Three ways to read it, each giving the same 80 µm:

```bash
# 1. Your installed PDK. open_pdks usually merges the pad cells into one LEF; if this file
#    is missing, run: grep -rl 'MACRO sky130_ef_io__gpiov2_pad' "$PDK_ROOT/sky130A/libs.ref/sky130_fd_io"
grep -A6 'MACRO sky130_ef_io__gpiov2_pad$' "$PDK_ROOT/sky130A/libs.ref/sky130_fd_io/lef/sky130_ef_io.lef" | grep SIZE
#    SIZE 80.000 BY 197.965 ;

# 2. The open_pdks source at the exact commit the flow used.
git clone --filter=blob:none --no-checkout https://github.com/RTimothyEdwards/open_pdks.git
cd open_pdks && git sparse-checkout set --no-cone 'sky130/custom/sky130_fd_io/*'
git checkout 8afc8346a57fe1ab7934ba5a6056ea8b43078e71
grep SIZE sky130/custom/sky130_fd_io/lef/sky130_ef_io__gpiov2_pad.lef
#    SIZE 80.000 BY 197.965 ;

# 3. SkyWater's own IO library (the cell inside the wrapper).
git clone --depth 1 https://github.com/google/skywater-pdk-libs-sky130_fd_io.git
grep SIZE skywater-pdk-libs-sky130_fd_io/cells/top_gpiov2/sky130_fd_io__top_gpiov2.lef
#    SIZE 80 BY 200 ;        (commit 63752cd, 2023-02-15)
```

Methods 2 and 3 were run for this page on 2026-11-15. Method 1 depends on where your PDK is
installed (`~/pdk` on the owner's machine). The power and ground pad cells in the same
library are 75 µm wide (`sky130_fd_io__top_power_hvc_wpadv2`, `sky130_fd_io__top_ground_hvc_wpad`).

The tile's own pins are a different pitch, set by Tiny Tapeout's template:

```bash
git clone --depth 1 https://github.com/TinyTapeout/tt-support-tools.git
awk '/- ui_in\[[01]\] /{n=4} n-->0' tt-support-tools/tech/sky130A/def/tt_block_3x2_pg.def
#    + LAYER met4 ( -150 -500 ) ( 150 500 )   + PLACED ( 138460 225260 ) N    (ui_in[0])
#    + LAYER met4 ( -150 -500 ) ( 150 500 )   + PLACED ( 135700 225260 ) N    (ui_in[1])
#    138.460 − 135.700 = 2.76 µm; pins are 0.30 µm × 1.00 µm (DEF units are nm)
```

Tiny Tapeout's multiplexer connects those tile pins to the pads; nobody routes a tile pin to a
pad directly.

## Metal layers

| Fact | Value | Kind | Source |
|---|---|---|---|
| Layers in SKY130 | local interconnect (li1) and five metals (met1 to met5) | spec | `sky130_fd_sc_hd__nom.tlef` ("created 14 layers, 25 vias" in the run's log) |
| Layers Tiqora routes on | li1 (inside cells), met1, met2, met3, met4 | measured | the run's log: "Setting signal max routing layer to: met4 and clock max routing layer to met4" |
| Layer Tiqora may not use | met5: Tiny Tapeout's power grid | spec + measured | [tinytapeout.com/specs/analog](https://tinytapeout.com/specs/analog/): "You are not allowed to use the metal 5 layer"; the `precheck` job's forbidden-layer check (met5.drawing / pin / label) passed |
| Power stripes | vertical met4 stripes, 38.87 µm pitch | measured | `src/config.json` `FP_PDN_VPITCH: 38.87` |

## Power domains

| Rail | Voltage | Kind | Source |
|---|---|---|---|
| Core (`VPWR`) | 1.80 V nominal; timing is signed off at 1.60 V (slow), 1.80 V (typical) and 1.95 V (fast) | spec | `VDD_PIN_VOLTAGE "1.80"` in open_pdks `sky130/openlane/config.tcl`; the corner names `ss_100C_1v60`, `tt_025C_1v80`, `ff_n40C_1v95` in the run's metrics |
| Ground (`VGND`) | 0 V | spec | `GND_PIN_VOLTAGE "0.00"`, same file; [tinytapeout.com/specs/analog](https://tinytapeout.com/specs/analog/) "VGND: Ground rail" |
| IO supply | 3.3 V on the demo board; the pads accept 1.71 to 5.5 V; inputs are **not** 5 V tolerant | spec | [tinytapeout.com/specs/gpio](https://tinytapeout.com/specs/gpio/) |
| Power domains inside Tiqora | one (`VPWR`/`VGND`); no level shifters, no power gating | measured | the tile has two power ports; `design__power_grid_violation__count: 0` |
| Core power | 6.8 mW at the typical corner, 50 MHz | estimate | `power__total 0.00683` W: OpenSTA with its default switching activity, not a measured chip |
| Worst IR drop | 0.08 mV on `VPWR` | estimate | `design_powergrid__drop__worst__net:VPWR` (OpenROAD PDN analysis) |

## What else has to be on the chip

Tiqora is one tile. A working chip needs all of this, none of which Tiqora's repository makes:

| IP | Made by | What it does |
|---|---|---|
| Pad ring of `sky130_ef_io__gpiov2_pad` cells, power pads, ESD | SkyWater / open_pdks, placed by Tiny Tapeout | connects the die to the package |
| Tiny Tapeout multiplexer and controller | Tiny Tapeout ([tt-multiplexer](https://github.com/TinyTapeout/tt-multiplexer)) | selects one project at a time; drives `ena`; routes `clk`, `rst_n`, `ui_in`, `uo_out`, `uio` |
| Power grid on met5 | Tiny Tapeout | delivers `VPWR`/`VGND` to the tile's met4 stripes |
| 64-pin QFN package and breakout or demo board | Tiny Tapeout | the demo board's microcontroller (RP2040; RP2350 on the newer board) supplies the clock (1 Hz to 66.5 MHz), reset and USB |
| QSPI Pmod (flash + 2 PSRAM) | off-chip | program and data memory |

## Signoff checks

| Check | Result | Run |
|---|---|---|
| Routing DRC (OpenROAD) | 0 | measured, run 50600021640 |
| Magic DRC | 0 | measured, same run |
| KLayout FEOL, BEOL, off-grid, zero-area, pin-label, nwell checks | 0 errors | measured, `precheck` job of the same run ("Precheck passed") |
| LVS (netgen) | 0 errors, 0 unmatched nets/pins | measured, same run |
| Antenna | 0 violations after repair (30 repair diodes, 68 antenna cells) | measured, same run |
| Setup timing, 9 corners | met everywhere; worst +6.31 ns at max_ss_100C_1v60, +9.78 ns at nom_tt (v34 setup-repair margins 8.0 / 6.0 ns, GitHub run 51706009478 on b495d97; +1.15 ns here on v29) | measured, same run. The slew repair costs slow-corner margin: +2.86 ns before it (run 43220480715), +1.28 ns with the first repair (run 44119238814) |
| Hold timing, 9 corners | met everywhere; worst +0.088 ns at min_ff_n40C_1v95 | measured, same run (+0.092 ns at min_ff with the v32-ttrobust2 flow settings, no `dfxtp_1` and a 0.12 ns post-route hold target, runs 51483155890, 51483159061, 51483162417, 51483165639; +0.097 ns before the slew repair, run 43220480715; +0.160 ns on v28 without the second repair, run 50584189528) |
| Max slew | 0 pins over the flow's 0.75 ns target at every corner | measured, same run (3,023 at max_ss before, run 43220480715). FIXED AND VERIFIED by two changes: `src/tp_drive.sv` puts `buf_4` drivers on the register-file read selects and taps (chip build only; `syn/regfile_read_equiv.ys` proves the new read ports equal the old), and `LAYERS_RC` makes placement and routing assume 2.2× the tech-LEF wire capacitance, which has no sidewall coupling. Without the drivers 17 pins stay (run 44055648178). The v28 RTL left 11 pins at max_ss, 3 at min_ss, 7 at nom_ss (run 50584189528), all on hold buffers (`dlygate4sd3_1`) inserted by the post-route timing repair after design repair had run, and on the register-file flip-flops feeding them; `src/config.json`'s `meta` block now runs `OpenROAD.RepairDesignPostGRT` a second time after `ResizerTimingPostGRT`: 0 (this run) |
| Max slew margin | worst 0.650 ns at max_ss_100C_1v60 (`_6524_/B2`), 100 ps under the 0.75 ns target; 0 pins above 0.675 ns, 22 above 0.600 ns; nom_ss 0.623 ns, min_ss 0.587 ns, every tt and ff corner under 0.39 ns | measured by `syn/slew_margin.py` (gds workflow step "Slew margin per corner"), GitHub run 51706009478 on v34-timing b495d97. Before the setup-margin change: worst 0.661 ns, 15 pins above 0.600 ns (branch exp-tt2-d 7ef5c0a) |
| Max capacitance | 0 at every corner | measured, same run (17 nets at max_ss before, run 43220480715) |
| Max fanout | 0 at every corner (limit 10) | measured, same run. FIXED AND VERIFIED: the clock root drove 16 H-tree branches (fanout 16 and a cap violation on `clknet_0_clk`, run 44089517415); `CTS_DISTANCE_BETWEEN_BUFFERS` 30 µm adds buffers along the tree |
| Gate-level test | pass | measured, `gl_test` job of the same run |
| Tape-out margin audit | `syn/signoff_audit.py`: seven gates (G7: every slew within the cells' 1.5 ns characterised range), run by the `gds` workflow | 7/7 pass, measured, same run |

The flow fails only on typical-corner timing (`TIMING_VIOLATION_CORNERS = *tt*` in LibreLane's
sky130 defaults), so a green `gds` job alone does not prove the slow corners or the electrical
checks. `syn/signoff_audit.py` makes those a visible gate.

## Pin audit

All 24 general-purpose pins have a function (`info.yaml`), and the public pinout is unchanged.
On the eight `uio` pins Tiqora drives the QSPI bus: `uio[0]`, `uio[3]`, `uio[6]`, `uio[7]` are
outputs only (chip selects and SCK), so their input halves (`uio_in[0]`, `[3]`, `[6]`, `[7]`) are
not read; `ena` is not read either (Tiny Tapeout holds it high while the project is selected).
Those five unread inputs are the five "input pins without antenna gate information" and the
five disconnected pins the flow reports; none is a critical disconnected pin
(`design__critical_disconnected_pin__count: 0`).
