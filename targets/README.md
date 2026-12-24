# Tape-out targets

Tiqora has one register-transfer level (RTL) core and several ways to make it
into a chip. Tiny Tapeout is one of them. This folder describes the others,
and `syn/targets/tapeout.py` turns each description into a ready LibreLane
3.0.14 configuration, generates the frame wrappers, checks everything, and
applies the same signoff gates to every hardened run.

Current numbers for every target are in [STATUS.md](STATUS.md), which is
generated. Nothing there is estimated: each number names the command and
the tool version that produced it.

## The targets

| Target | What it is for | Top | Built by |
|---|---|---|---|
| `tt-sky130` | Tiny Tapeout shuttle tile (the current submission) | `tt_um_normansrule_tiqora` | `.github/workflows/gds.yaml` |
| `sky130-macro` | a hard macro for any sky130 chip: your own SoC, a multi-project die, another user area | `tiqora_macro` | `targets.yaml`, LibreLane |
| `sky130-macro-modes` | the full sky130 chip with the CPU / GPU / TPU modes (`TIQORA_MODES`, docs/MODES.md): the same pins, plus the mode register, GPU byte SIMD and TPU MAC | `tiqora_macro_modes` | `targets.yaml`, LibreLane |
| `sky130-macro-periph` | the full sky130 chip with the watchdog and the two PWM channels (`TIQORA_PERIPH_PLUS`, docs/PERIPH.md): the same pins; a PWM channel takes the place of a `gpio_out` pin's function | `tiqora_macro_periph` | `targets.yaml`, LibreLane |
| `caravel-sky130` | the Efabless Caravel user project area (the chipIgnite harness) | `user_project_wrapper` around `tiqora_caravel_core` | `targets.yaml`, two LibreLane stages |
| `openframe-sky130` | the Efabless Openframe padframe: Tiqora is the whole chip, 44 GPIO, no management core | `openframe_project_wrapper` around `tiqora_openframe_core` | `targets.yaml`, two LibreLane stages |
| `gf180-macro` | the same macro on GlobalFoundries gf180mcuD, 5 V cells | `tiqora_macro` | `targets.yaml`, LibreLane |
| `ihp-macro` | the same macro on IHP SG13G2 (130 nm, 1.2 V cells), for IHP's open shuttles | `tiqora_macro` | `targets.yaml`, LibreLane |

Every target builds the same core: the Tiny Tapeout source list in
`info.yaml` minus the Tiny Tapeout top (rule T2). `sky130-macro-modes` adds
the two accelerator units (`src/accel/`) after it and synthesises with
`TIQORA_MODES` on top of the inherited defines (`[design] defines`); the
Tiny Tapeout tile never defines it (`syn/tile_identity.sh`).
`sky130-macro-periph` does the same with the watchdog and PWM blocks
(`src/periph/tp_wdog.sv`, `tp_pwm.sv`) and `TIQORA_PERIPH_PLUS`, which the
tile never defines either. What a target adds is a
top, a process design kit (PDK), a die, a clock and, for a frame, a pin map.

```
src/targets/tiqora_macro.sv          plain-pin macro (hand-written, small)
src/targets/tiqora_macro_modes.sv    the same with the modes; fails to build without TIQORA_MODES
src/targets/tiqora_macro_periph.sv   the same with the watchdog and PWM; fails to build without TIQORA_PERIPH_PLUS
src/targets/tiqora_caravel_core.sv   generated: Caravel pad logic + the macro
src/targets/user_project_wrapper.sv  generated: Caravel's fixed wrapper, wiring only
src/targets/tiqora_openframe_core.sv generated: Openframe pad logic + the macro
src/targets/openframe_project_wrapper.sv  generated: Openframe's fixed wrapper
targets/<name>.toml                  one file per target: the only thing you edit
targets/<name>/config.json           generated LibreLane config (macros)
targets/<name>/core.json, wrapper.json    generated LibreLane configs (frames)
targets/caravel-sky130/user_defines.v     generated Caravel GPIO power-on modes
targets/results/<name>.json          measured synthesis and timing
targets/_mutants.toml                RTL mutants for the lockstep bench
syn/targets/                         the shared tool and PDK / frame facts
```

`syn/targets/` is byte-identical in this repo and in Tiqora-Serial
(`docs/shared_flow.sha256`, checked by `make -C test shared`).

## Commands

```bash
python3 syn/targets/tapeout.py list          # the targets
python3 syn/targets/tapeout.py check         # rules T1-T13 below
python3 syn/targets/tapeout.py generate      # after editing a targets/*.toml
make -C test targets                         # check + lint + lockstep bench + all mutants

# measured synthesis and pre-layout timing, with a real PDK:
python3 syn/targets/tapeout.py synth sky130-macro --pdk-root ~/pdk --pdk-label "open_pdks ..."
python3 syn/targets/tapeout.py sta   sky130-macro --pdk-root ~/pdk   # needs OpenSTA (`sta`)

# full hardening (what CI runs; Docker and an hour or more per target):
pip install librelane==3.0.14
python3 syn/targets/tapeout.py harden sky130-macro
python3 syn/targets/tapeout.py signoff sky130-macro targets/sky130-macro/runs/core/final/metrics.json

# gate-level lockstep (G7) on any netlist, with the PDK's own cell models:
python3 syn/targets/tapeout.py glsim sky130-macro --pdk-root ~/pdk --netlist <netlist.v> --mutants
# the same, and on a mismatch walk the first X on an output back to its source:
python3 syn/targets/tapeout.py glsim sky130-macro --pdk-root ~/pdk --netlist <netlist.v> --xtrace
```

`--pdk-root` is the directory that holds `sky130A/`, `gf180mcuD/` or
`ihp-sg13g2/` (a Ciel store such as `~/.ciel` works too).

## What is checked, and how each check is itself tested

`tapeout.py check` (rule numbers are in the tool's header):

- **T1** each target file has the keys its kind needs and a known PDK.
- **T2** every target builds the shared core first.
- **T3** the Tiny Tapeout target agrees with `info.yaml` and `src/config.json`.
- **T4** a frame's pin map: pads exist, none is reserved (Caravel pads 0-4),
  none is used twice, every macro pin reaches a pad, the clock pad is an input.
- **T5** every generated file matches what the tool generates now.
- **T6** every LibreLane variable is a current LibreLane 3.0.14 name
  (`syn/targets/librelane_vars.json`, taken from the pinned wheel). The
  upstream Caravel and Openframe configs use OpenLane 2 names, several of
  which LibreLane 3 has dropped or renamed; the generated configs use the
  new names.
- **T7** a generated wrapper has exactly the ports of the pinned upstream
  wrapper (`syn/targets/frames.json`, extracted by `tapeout.py
  refresh-frames` from efabless/caravel_user_project f534826 and
  efabless/caravel_openframe_project c3946a4).
- **T8** synthesised cell area fits the die under the target's cap.
- **T9** every key a sky130 target inherits from the Tiny Tapeout config
  (`inherit_tt`) exists in `src/config.json`, is a LibreLane variable and is
  not also set in the target's own `[librelane]` table. The tile's slew,
  RC and repair settings are measured fixes; inheriting them by name keeps
  every sky130 target on the same numbers. `inherit_tt` may also name
  `meta.substituting_steps`, the tile's extra flow steps (a second post-route
  design repair), which then may not be set by the target as well.
- **T10** a target's `substituting_steps` (its own `[substituting_steps]`
  table, or inherited) name steps of LibreLane 3.0.14's Classic flow, so
  the run inserts the step the file means instead of failing to start.
- **T11** a macro's `[pnr_limits]` (max transition, max capacitance) are
  only tighter than the PDK's limits, and no SDC file is set by hand. The
  tool generates `pnr.sdc` (LibreLane's `base.sdc`, then the tighter limits)
  for place and route and `signoff.sdc` (`base.sdc` alone) for signoff.
  Signoff has to be pinned: with only `PNR_SDC_FILE` set, LibreLane's signoff
  STA read the place-and-route SDC as well (measured, run 50752563250: the
  signoff limit became 2.0 ns), and the gates would count against a limit
  the target chose rather than the PDK's.
- **T12** a carrier core that faces its frame: the core lies inside the
  frame die, its row bands and logic box inside the core, its
  `pin_order.cfg` names exactly the core's signal pins, and every pin, at
  the place LibreLane's IO placer gives it (worked out from the file and
  the PDK's tracks in `pdks.toml` `io_pins`), sits on the same side as its
  frame pin and no further along the edge than the gap between core and
  die edge.
- **T13** a target's `[lockstep]` table, which changes its bench and G7 for
  a feature build: only known keys (`defines`, `rtl`, `programs`,
  `netlist_mutants`, `harden_mutants`); every feature define the target
  synthesises with (`[design] defines`) is also a bench define, so the
  reference RTL has the feature too (a target with feature defines needs
  the table); its extra RTL exists; each program is built by
  `test/Makefile` `prog`; each netlist mutant is `net-stuck:NET[i]`.

`make -C test targets` also runs `test/tb_targets.sv`: the plain macro, the
generated Caravel top and the generated Openframe top run in lockstep with
the Tiny Tapeout top on three programs (Xpulse, every RV32E instruction, the
timebase wrap), with random capture inputs, and every output pin and output
enable is compared on every clock from reset on. It also checks pad rules:
input pads never drive, an Openframe pad that drives is in a driving mode.

With `TB_MODES` (the `sky130-macro-modes` `[lockstep]` defines) the bench
builds the reference with `TIQORA_MODES` too, puts `tiqora_macro_modes` in
the macro's place and, on `modes.hex` (`sw/mkmodes.py`, the program `make
modes` runs: CPU -> GPU -> TPU -> CPU, every GPU and TPU instruction in
every wrong mode, malformed switches, mode switches across a TRIG0
deadline), also checks after the run: every PSRAM result slot of the macro
copy and of the reference against `sw/modes_model.py`
(`modes_expect.txt`), including the slots a trapped instruction must have
left alone; the reference's trap log against the expected trap PCs, in
order; and the macro's ILLEGAL pin rising the clock after the first
wrong-mode trap. `make targets` runs it on the RTL macro
(`targets-bench-modes`: modes.hex, then the three programs above).

With `TB_PERIPH` (the `sky130-macro-periph` `[lockstep]` defines) the
reference is built with `TIQORA_PERIPH_PLUS`, `tiqora_macro_periph` takes
the macro's place and, on `periph_gl.hex` (`sw/mkperiphgl.py`: the story of
`make periph`'s C program, assembled in Python because the harden job has
no C compiler: PWM directed cases and random steps from `sw/mkperiph.py`'s
generator, then the watchdog started with a 2,048-clock timeout, locked,
kicked in time, starved, then fed a wrong key; the chip boots three times,
with the stage in PSRAM), the bench checks after the run the ten register
read-back slots in both copies' RAM against the contract
(`periph_gl_expect.txt`) and that the reference's internal reset rose
exactly twice. It also writes `periph_gl_trace.txt`: the reference's
peripheral stores, the macro's pins and the reset edges. `test/Makefile`
then replays it through `sw/periph_model.py`, which must predict every GPIO
and PWM pin of the macro on every clock and both watchdog resets; in G7
the macro is the routed netlist. `make targets` runs it on the RTL macro
(`targets-bench-periph`: periph_gl.hex, then the three programs).

Each check has mutants (`tapeout.py mutants`, `tapeout.py rtl-mutants`):
43 broken target descriptions, 710 broken or missing signoff metrics and 17
broken RTL lines or pin maps, each of which must make the check fail. Four
of the RTL mutants break the modes in RTL that the reference shares (a GPU
saturating add, TMAC accumulation, a GPU instruction legal outside GPU
mode, MSET's mode field), so only the modes bench's slot and trap checks
can catch them; four more do the same to the watchdog and PWM (a wrong key
ignored, FIRED not cleared, a PWM output one tick long, channel 1 winning a
shared pin), caught only by the periph bench's slots, reset count and
model; an RTL mutant may name its own `bench`.

## Signoff gates

`tapeout.py signoff` reads a LibreLane `final/metrics.json`. A missing metric
fails its gate: an unreported number is not a passing one.

| Gate | Passes when |
|---|---|
| G1 | setup slack ≥ the target's floor at **every** STA corner (LibreLane itself only fails on typical corners by default) |
| G2 | hold slack ≥ the floor at every corner |
| G3 | router DRC, Magic DRC, KLayout DRC, illegal overlaps, LVS errors and antenna nets are all 0 |
| G4 | max slew, capacitance and fanout violations within the target's allowance at every corner |
| G5 | no unmapped cells, synthesis check errors or power-grid violations |
| G6 | placed utilisation under the target's cap |
| G7 | the routed netlist (`final/nl`) runs `tb_targets.sv` in lockstep with the RTL Tiny Tapeout top, on the PDK's own cell models (Icarus Verilog); for a `[lockstep]` target with that table's defines, RTL and programs (and mutants, with `harden_mutants`) |

G7 has its own mutants: `glsim --mutants` turns every inverter in the
netlist into a buffer, then ties the widest output port to 0; the bench
must fail both. Two simulator facts it handles: sky130 and gf180 models
need `FUNCTIONAL` and a unit delay, and the IHP models feed their flops only
from `$setuphold` delayed copies that Icarus never drives, so a copy of the
model drives each `delayed_X` from `X` (`gl_drive_delayed` in `pdks.toml`).
`glsim --mutants` also checks one netlist change that must not matter: every
use of the clock goes through eight more zero-delay buffers (`clock-tree`),
as clock-tree synthesis adds, so a flip-flop sees the edge a few delta
cycles later. The bench must give the same result. It did not before the
bench released reset with a non-blocking update: with a blocking one, the
new `rst_n` reached some flip-flops' D pins before their clock edge did, part
of the routed sky130 macro left reset a clock early and loaded X from
never-written registers (G7, targets run 50621319678). Reverting that line
makes the `clock-tree` variant fail on the synthesised netlist. For an
integrator the same fact reads: `rst_n` is a synchronous input, timed like
every other pin (IO_DELAY_CONSTRAINT); drive it from a reset synchroniser,
not straight from an asynchronous source.
A target may add netlist mutants of its own (`[lockstep] netlist_mutants`,
`net-stuck:NET[i]`: every cell input that reads that register bit reads 0
instead) and ask `harden` to run all the netlist mutants and variants on
the routed netlist as part of G7 (`harden_mutants`). `sky130-macro-modes`
does both, with GPU mode's register bit (`u_core.mode[0]`: every MSET GPU
leaves the core in CPU mode) and one TPU accumulator bit
(`u_core.u_mac.acc[5]`); its G7 passes only if the bench passes on the
routed netlist, fails on each of the four mutants and passes on the
`clock-tree` variant. `sky130-macro-periph` does the same with four
registers: bit 11 of the watchdog's clock count (`u_wdog.cnt[11]`: with
TO 0 the starved watchdog never resets the chip), bit 3 of its reset-hold
count (`u_wdog.bite_cnt[3]`), PWM channel 1's output (`u_pwm.out[1]`) and
bit 3 of the SPI master's half-period count (`u_spi.phase[3]`: no frame ever
ends, so BUSY never clears).
When G7 fails, `harden` (and `glsim --xtrace`) dumps the netlist instance
until the first mismatch and walks the first X on an output pin back to its
source: a flip-flop never loaded since time 0, a cell whose output went X
with every input known, a constant X or a top input. Diagnostics only.

The `harden` job in `.github/workflows/targets.yaml` runs LibreLane for each
target and then these gates; the job fails when a gate fails, and its log ends
with the whole metrics file and the gate table.

## Choices made for each target, and why

- **Clock.** `sky130-macro` and `openframe-sky130` use 25 ns: the same RTL on
  main missed 20 ns at the slow corner by 2.30 ns after routing (Tiny Tapeout
  gds run 40624722131, branch real-numbers-main). Caravel uses 25 ns because that is caravel_user_project's
  own setting for `wb_clk_i`. `gf180-macro` uses 70 ns, set from its
  measured routed slack at 60 ns plus about 7% margin (see its file). Pre-layout timing in STATUS.md has no
  wires and an ideal clock, so it is a bound, not a rating.
- **Routing and timing repair** copy the settings the Tiny Tapeout 3x2 run
  converged with (`src/config.json` explains each). Macros stop at met4 with
  a single-layer power grid so a frame can route met5 over them.
- **Caravel** takes its clock from `wb_clk_i` and its reset from `wb_rst_i`,
  and puts the Tiny Tapeout pins in order on pads 8-31 (ui, uo, then the QSPI
  Pmod). The Wishbone, logic-analyser and interrupt outputs are left
  undriven, as in the upstream example. `user_defines.v` sets each used pad's
  power-on mode; unused pads stay with the management core.
- **Openframe** takes its clock from pad 38 and puts flash and UART where the
  upstream example SoC has them. Every pad's digital mode comes from the
  example's own encodings. The core drives the other seven static pad
  controls (analog, hold, input-buffer mode, trip point, slew) to 0, so
  every wrapper net runs from the core to one pad. Upstream ties four of
  them to `gpio_loopback_zero` in the wrapper instead; with those ties the
  router could not reach 24 left-edge pins.
  Upstream's Openframe floorplan template declares its supply pins as
  signal pins; the wrapper stage reads a copy with those 14 pins marked
  as power or ground and nothing else changed (`template_power_pins` in
  `syn/targets/frames.toml`), as the Caravel template already marks them.
  That copy also lengthens every pin shape 0.5 um into the die
  (`template_pin_extend_um`): upstream's pins reach 0.28 um in, short of a
  routing track on the left and bottom edges, and detailed routing stopped
  with 22 pins it could not reach (DRT-1231).
- **Carrier floorplan (Caravel and Openframe).** The core fills the frame
  but for a margin (Caravel 40 um, Openframe 100 um, inside its power ring),
  with each core pin opposite the frame pin it is wired to
  (`pin_order.cfg`, generated from the frame template's pin positions in
  `frames.json`). The wrapper is wiring only, so its wires are now the
  margin, not millimetres: with a 380 um core in one corner, every pad wire
  in the cell-less wrapper failed max slew and capacitance (about 1 mm of
  sky130 met3 is already 0.2 pF), and repeaters cannot go where there are
  no powered rows. The long pad wires are inside the core, where design
  repair buffers them. Rows exist only in 30 um bands every 400 um and a
  logic box in the middle (`row_bands_um`, `logic_box_um`,
  `FP_OBSTRUCTIONS`), so the core is not millimetres of fill cells; every
  band runs the full width, so each row crosses the core's power stripes.
  Global placement may use only the logic box (`PL_SOFT_OBSTRUCTIONS` on
  the rest): left free, it spread the logic over the whole die towards the
  pins and the core's own paths failed setup by tens of nanoseconds.
  Repair buffers, tie cells and the clock tree still go into the bands.
  With most of the die blocked, global placement diverged at its default
  step bound and left a fifth of the cells overlapping, which detailed
  routing could not untangle; a smaller bound (`PL_MAX_PHI_COEFFICIENT`
  1.02) converges. The cells wired to one side's pins still gather at that
  side of the box, so the box is filled to 20% only and each cell is
  padded by two sites on either side in global placement.
- **sky130-macro-modes** is `sky130-macro`'s recipe (the same inherited
  Tiny Tapeout settings, the same `[librelane]` table, 25 ns) on a die sized
  from its measured cell area: 78,293 µm² synthesised (Yosys 0.33,
  sky130_fd_sc_hd tt liberty; 23,000 µm² more than the plain macro, the
  TPU multiplier and GPU lanes) is 37.0% of 460 × 460 µm, the plain
  macro's 38.2% ratio, which placed at 62.3% (run 50766247310); it placed
  at 55.3% (run 51105508202). That run passed every gate and G7 but one:
  a single net at 0.7558 ns against the 0.75 ns slew limit at
  max_ss_100C_1v60, so place and route now repairs against 0.70 ns
  (`[pnr_limits]`; signoff keeps the PDK's 0.75 ns). At 0.65 ns the first
  post-route repair did not finish in 5.5 h (run 51111622083).
- **sky130-macro-periph** is the same recipe again, with the modes
  target's 0.70 ns place-and-route slew limit from the start, on a die
  sized from its measured cell area: 67,614 µm² synthesised with the
  watchdog, PWM and SPI master (Yosys 0.33, sky130_fd_sc_hd tt liberty,
  `tapeout.py synth`) is 38.3% of
  420 × 420 µm, the ratio at which the other two sky130 macros placed at
  56% to 62%. It placed at 63.3% and signed off 55/55 with G7 the first
  time (worst setup +4.101 ns at max_ss_100C_1v60, worst hold +0.156 ns at
  min_ff_n40C_1v95; LibreLane 3.0.14, run 51469587577); without the SPI
  master it placed at 60.9% (run 51456486189).
- **gf180** changes nothing in the RTL: the core has no technology cells.
- **IHP SG13G2** changes nothing in the RTL either. Its cell rows are
  3.78 um tall against sky130's 2.72, so the same logic is about twice the
  area; the die is sized from measured synthesis area. The clock root
  buffer is spaced into a real tree (`CTS_DISTANCE_BETWEEN_BUFFERS`),
  because the library's fanout limit is 8.
- **Not targets:** LibreLane pins three PDK families (`pdk_hashes.yaml`:
  sky130, gf180mcu, ihp-sg13g2), and each has a target here. IHP's
  SG13CMOS5L is in Ciel 3.2.0 but has no LibreLane configuration; the open
  55 nm ICsprout kit is in neither; the predictive kits (FreePDK45, ASAP7)
  cannot be manufactured.

## Adding a target

1. Copy the closest `targets/*.toml` and edit it. For a new frame, add it to
   `syn/targets/frames.toml` (with its pinned source) and run
   `tapeout.py refresh-frames`; for a new PDK, add it to `pdks.toml` with the
   files its numbers come from.
2. `python3 syn/targets/tapeout.py generate`, then `check`.
3. Add the new top to `test/tb_targets.sv` and `make -C test targets`.
4. Add the target to the `harden` matrix in `.github/workflows/targets.yaml`.

## Not done yet

- No target other than Tiny Tapeout has a signed-off layout until its
  `harden` job is green; STATUS.md says so per target.
- The frame stage of Caravel and Openframe follows the upstream configs
  translated to LibreLane 3 names; it has not been run before this change.
  Neither upstream precheck (Caravel's mpw_precheck, the Openframe checks) is
  run here.
- Pad timing: input and output delays are 20% of the period at every target,
  not values from a pad datasheet.
