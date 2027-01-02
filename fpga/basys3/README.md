# Tiqora on a Digilent Basys 3

Run the exact RTL that goes to silicon on a [Digilent Basys 3](https://digilent.com/reference/programmable-logic/basys-3/start)
(Artix-7 XC7A35T), with no other hardware. The board's USB port powers it, programs the FPGA,
and is Tiqora's serial port — so you program Tiqora in C, over USB, exactly the way you
will program the chip.

## What you need

- a Basys 3 and a micro-USB cable
- [Vivado ML Standard](https://www.xilinx.com/support/download.html) (free; the XC7A35T is supported)
- optionally, the Tiny Tapeout **QSPI Pmod** on port JA to test with the real memory chips
  (`make bit PMOD=1`). Without it, the flash and both RAMs are emulated in the FPGA's block RAM
  by `fpga/qspi_emu.sv`, which follows the same datasheet rules as the real chips: they ignore
  fast transactions until Tiqora's own wake-up sequence sets them up.

## The board, as Tiqora sees it

| Board | Tiqora | Notes |
|---|---|---|
| 100 MHz oscillator | `clk` | divided to 50 MHz, the chip's target |
| BTNC | reset | press and release to restart |
| SW0–SW2 | `ui_in[2:0]` read latency | sampled during reset; **leave down (000)** with the emulator |
| SW7 | `ui_in[7]` BOOT | up while pressing BTNC → UART bootloader prints `TP>` |
| BTNL / BTNR / BTNU (or SW4–6) | `ui_in[4..6]` capture inputs 4–6 | every edge is timestamped |
| USB serial (RX) | `ui_in[3]` UART RX | 115,200 baud |
| USB serial (TX) | `uo_out[4]` UART TX | also on LED 4 |
| LED 0–7 | `uo_out[7:0]` | TRIG0, TRIG1, EVT, OVF, UART TX, HALT, ILLEGAL, HEARTBEAT |
| LED 8 / 9 / 10 | flash / RAM A / RAM B selected | memory activity |
| LED 15 | reset released | |
| 7-segment | `uo_out` · `ui_in` in hex | the dot separates them |
| Pmod JA (with `PMOD=1`) | `uio[7:0]` | the QSPI Pmod plugs straight in |

## Build and load

From `fpga/basys3` (on Windows, run the same Tcl from the Vivado Tcl shell in this folder):

```bash
make image        # compile sw/examples/basys3_demo.c into flash.mem (already done; redo after edits)
make bit          # Vivado: synthesis, place and route, timing check, bitstream (~5–10 min)
make prog         # load it into the board over USB
```

`make bit` stops with an error if timing at 50 MHz is not met. Reports land in `build/`.

## What you should see

Open a serial terminal at **115,200 baud** on the board's serial port (the second of the two
ports the board creates: `/dev/ttyUSB1` on Linux, a `COM` port in Windows Device Manager):

```
Tiqora on Basys 3. Press BTNL, BTNR or BTNU, or type something.
BTNL pressed  at tick 152337402
BTNL released at tick 157902118
you typed 'x'
```

LED 0 blinks once a second, timed by the hardware timebase. Ticks are 20 ns. Mechanical buttons
bounce; the demo ignores edges less than 10 ms after the previous one on that button, using the
hardware timestamps, so each press prints once. LED 7 (HEARTBEAT) blinks on its own, with no
software at all — if it doesn't, the bitstream isn't running.

## Run your own programs

Three ways, as on the real chip:

1. **Over USB, no rebuild:** put SW7 up, press BTNC (the terminal shows `TP>`), close the
   terminal, then from the repository root:
   ```bash
   cd sw && make TOOLCHAIN=zig RAM=1                      # builds camera_sync.bin for RAM
   python3 tpload.py -p /dev/ttyUSB1 camera_sync.bin --monitor
   ```
   (`-p COM5` or similar on Windows.) The program runs from emulated RAM A.
2. **Baked into the bitstream:** `make image PROG=path/to/your.c && make bit && make prog`.
   It runs from emulated flash on every reset, with SW7 down.
3. **The real Pmod:** `make bit PMOD=1`, and write programs to its flash with the Tiny Tapeout
   flasher, as on the demo board.

The emulated memories are smaller than the real ones: programs must fit in 32 KB of flash, and
each RAM holds 64 KB (addresses wrap, so the stack at the top of RAM A still works).

## Qualify your board, in one command

The first real-board run should be the qualification, not the demo: it checks the board against
the same transcript the simulation checks, and writes a report you can keep.

```bash
make bit-open-qualify    # or take the prebuilt build/qualify/tiqora_basys3_qualify.bit
openFPGALoader -b basys3 build/qualify/tiqora_basys3_qualify.bit     # or Vivado's hardware manager
pip install pyserial
python3 qualify.py -p /dev/ttyUSB1 --bit build/qualify/tiqora_basys3_qualify.bit   # COM5 etc. on Windows
```

(With Vivado instead: `make image PROG=../../sw/examples/basys3_qualify.c && make bit && make prog`.
In WSL2 the board's USB serial port reaches Linux through `usbipd`; running `qualify.py` from
Windows Python with `-p COMn` avoids that.)

`sw/examples/basys3_qualify.c` waits for the host, so nothing races the reset. `qualify.py` then:

1. **link**: sends `t`; the board must answer with its timebase (if not: press BTNC, check the port)
2. **checks**: sends `q`; the board prints C start-up results (.data, .bss, the stack, multiply and
   divide, an indirect call), a 256-word external RAM test, an Xpulse wait, a software event through
   the queue, a 5-pulse deadline train on LED 0, and the sticky LATE flag. The transcript must equal
   `QUAL_EXPECT` in `qualify.py` character for character
3. **clock**: two `t` readings 5 s apart, timed by your computer: the board's timebase must run at
   50 MHz within 1% (a wrong clock divider or a wrong bitstream fails here)

It prints PASS or FAIL per step, writes `qualify_report.md` (date, port, the bitstream's SHA-256, the
whole transcript, each verdict) and exits 0 only if all three pass. Send that report back: it is the
evidence that turns "nothing has run on a real board" into a measured result.

Before a board: `make qualify-selftest` runs the checker against a simulated board, good and broken
in seven ways (8 cases), and `make sim-qualify` runs `basys3_qualify.c` on the simulated board, driven
the way `qualify.py` drives the real one, against the same `QUAL_EXPECT`, then captures BTNL and,
in the middle of a second `q`, presses BTNC: the chip must boot again and repeat the whole transcript
(15 checks, v27). Both run in `make -C test basys3-qualify`; `make -C test audit-mutants` breaks the
program, the checker and the board's reset and must notice every one.
`make netlist-qualify` runs the same program on the netlist the bitstream is placed from, board pins
only, driven the same way (`open/tb_pins_qualify.sv`): 7 of 7 pass (v24, about 45 minutes). It needs
the open-flow tools and `UNISIMS` (see `make netlist`).

## Simulation, before you have a board

```bash
make sim          # the whole board design at 100 MHz: five runs, about ten minutes
```

1. the C self-test from emulated flash, with data and stack in emulated RAM: every character checked
2. the bootloader over the USB serial pin, then the same program from emulated RAM
3. the demo: a button press, a bouncing press reported once, and an echo
4. the CPU, GPU, TPU, CPU program (`make sim-modes`)
5. the board qualification program (`make sim-qualify`, above)

All pass. `make resources` gives a Yosys estimate for the XC7A35T: about 1,800 LUTs (9%),
750 flip-flops (2%) and 40 of 50 block RAMs (80%, nearly all of it the memory emulator).

`make record` runs the demo once more with `rec_basys3.sv` beside the bench, which writes what the
board shows to `docs/fpga/basys3_demo.rec`; `python3 docs/tools/fpga_media.py` turns that into
the README's board animation. It is a simulation: timing is shortened (8 clocks per UART bit,
LED 0 toggling every 40,000 ticks), and nothing has run on a real board.

## If something is wrong

| Symptom | Likely cause |
|---|---|
| LED 7 not blinking | bitstream not loaded, or BTNC held down |
| nothing in the terminal | wrong serial port (try the other one), or wrong baud rate |
| garbage in the terminal | baud rate is not 115,200, or `flash.mem` came from a simulation build: run `make image` again |
| LED 6 (ILLEGAL) on | SW0–SW2 not all down during reset, with the emulator |
| `TP>` never appears | SW7 must be up *while* BTNC is pressed and released |

## Status

Verified here: Verilator lint of the whole FPGA design, the three board-level simulations above,
Yosys synthesis for Artix-7, and the Tcl scripts' flow (run with stand-ins for Vivado's
commands). `make bit-open` (no Vivado: Yosys, nextpnr-xilinx, prjxray) builds a bitstream and
fails unless nextpnr checked the 50 MHz clock at 50 MHz; nextpnr ignores the XDC's
`create_generated_clock`, so the open flow adds `create_clock -period 20` on the `clk50` net.
Not yet run: Vivado itself and a real board. The first real test is the qualification above:
load the bitstream, run `qualify.py`, and send back `qualify_report.md`.
