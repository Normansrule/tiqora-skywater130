# Bringing up Tiqora on a real board

**This guide needs a fabricated Tiqora chip.** It exists only after the design has been
submitted to a Tiny Tapeout shuttle and manufactured, which takes months. Until then, a demo board
cannot run Tiqora: selecting `tt_um_normansrule_tiqora` fails because it isn't on that chip.
To write and run programs today, use the simulator: `cd test && make run PROG=../sw/examples/hello.c`
(see the README).

Everything here has been checked in simulation, at gate level, and against strict models of the
real memory chips. Where a step depends on something only a board can confirm, it says so.

**Windows / WSL2:** a USB device plugged into Windows is not visible inside WSL2 by default. Either
run `mpremote` from Windows itself (`python -m pip install mpremote`, then `python -m mpremote` in
PowerShell), or forward the demo board into WSL2 with [usbipd-win](https://github.com/dorssel/usbipd-win):
in an administrator PowerShell, `usbipd list`, then `usbipd bind --busid <id>` once, then
`usbipd attach --wsl --busid <id>` each time you plug it in.

## What you need

- a Tiny Tapeout demo board with the chip that contains Tiqora
- the **Tiny Tapeout QSPI Pmod** (16 MB flash + two 8 MB RAMs), plugged into the bidirectional
  (uio) Pmod header
- a USB-C cable, and a computer with Python 3

That's all. A separate USB-to-UART adapter is optional (see "Full speed" below).

## 0. One command: the bring-up ladder

`tpboot.bringup()` does the whole of this page on its own and stops at the first step that fails,
with that step's likely cause. Build the qualification program for the demo board's clock and copy
both files over:

```bash
make -C sw demoboard                      # writes sw/qualify_demoboard.bin
mpremote cp sw/demoboard/tpboot.py :tpboot.py
mpremote cp sw/qualify_demoboard.bin :qualify.bin
mpremote exec "import tpboot; tpboot.bringup('qualify.bin')"
```

| Rung | What it watches | Passing proves |
|---|---|---|
| 1 pins | TX, HALT, ILLEGAL, clocked and held in reset | the right project is selected, powered and in reset |
| 2 bootrom | the boot ROM's `TP>` prompt | clock and the chip-to-board serial path |
| 3 clock | the HEARTBEAT period (bit 23 of the timebase) | the chip runs within 1% of the requested clock |
| 4 load | the byte sum and `K` after the program is sent | board-to-chip serial and QSPI RAM writes |
| 5 program | the `q` transcript, against `fpga/basys3/qualify.py --expect` | C start-up, multiply and divide, RAM, Xpulse wait, the event queue, a pulse train |
| 6 timebase | two `t` readings, against the board's microsecond counter | the timing unit counts true time |
| 7 capture | `c`, then the board holds `ui_in[4]` high for 50 ms: two events come back | the capture path and the event queue; the edges are stamped the board's hold time apart |

It ends with `BRING-UP PASSED: 7 of 7 rungs passed`, or names the rung it stopped at, the rungs it
skipped and the likely cause. The same ladder runs, good and with a fault at each rung, against a
simulated demo board (`make -C test bridge`), and the same program through the boot ROM at the RTL's
pins (`make -C test demoboard`, where a pin held 5000 clocks comes back as two events exactly 5000 ticks
apart). Neither is a measurement on silicon: there is no chip yet.

## 1. First power-up: is it alive?

Select `tt_um_normansrule_tiqora` in the Tiny Tapeout Commander (or from the demo board's
MicroPython: `tt.shuttle.tt_um_normansrule_tiqora.enable()`), clock it at 50 MHz, and release
reset. With no program at all, the outputs already show their built-in functions:

| Pin | What you should see |
|---|---|
| `uo_out[7]` HEARTBEAT | blinking about 3 times a second (bit 23 of the timebase at 50 MHz) |
| `uo_out[4]` UART TX | steady high (idle) |
| `uo_out[5]` HALT, `uo_out[6]` ILLEGAL | low, unless an empty or erased flash made the core run into garbage |

**If the heartbeat doesn't blink, nothing else will work** — the clock or reset isn't reaching
the design. On the demo board's 7-segment display, the heartbeat is one segment.

## 2. Set the memory read latency

Tiqora samples `ui_in[2:0]` while reset is held and uses it as the QSPI read latency, to make
up for the delay through the Tiny Tapeout pads and the Pmod wiring. TinyQV, a similar design on
the same Pmod, runs with latency 1 at 64 MHz on real silicon, so **start with `ui_in[2:0] = 1`**
(`ui_in[0]` high during reset). If programs misbehave, try 2; at low clock rates, 0 also works.
`tpboot.py` sets 1 for you.

The memory chips themselves need no setup: 2 µs after every reset Tiqora puts the flash into
continuous quad read and both RAMs into QPI mode, whatever state they were left in.

## 3. Program it — three ways

### a. Over the demo board's own USB-C port (nothing else needed)

`sw/demoboard/tpboot.py` runs on the demo board and acts as the serial cable. It clocks Tiqora
at 4.17 MHz, which makes the chip's UART exactly 9600 baud (434 clocks per bit, the reset value),
a rate MicroPython can bit-bang reliably.

```bash
python -m pip install mpremote ziglang pyelftools
cd sw && make TOOLCHAIN=zig RAM=1                    # camera_sync.bin, linked for RAM
mpremote cp demoboard/tpboot.py :tpboot.py
mpremote cp camera_sync.bin :app.bin
mpremote exec "import tpboot; tpboot.load('app.bin')"
```

It holds `ui_in[7]` high through reset (the boot strap), waits for `TP>`, sends the program,
checks the chip's checksum, then prints whatever your program sends. The protocol and bit timing
are tested on a PC against a simulated chip with 15 µs timing jitter, ±2 % clock error and
counter wrap-around (`python3 sw/demoboard/test_tpboot.py`); the board-specific parts — the SDK
calls and pin numbers, which come from the SDK's own pin map — can only be confirmed on a board.

Trade-off: at 4.17 MHz your program runs 12× slower than at 50 MHz, and any timing constants
in it scale the same way. Write them from `TP_TICKS_PER_SECOND` (in `sw/tp_io.h`) and build with
`-DTP_CLK_HZ=4166400 -DTP_BAUD=9600`: a second stays a second, and `BAUD_DIV` stays 434.

### b. Full speed, with a USB-UART adapter

Wire any 3.3 V USB-to-UART adapter: its TX to `ui_in[3]`, its RX to `uo_out[4]`, ground to ground.
Clock Tiqora at 50 MHz, hold `ui_in[7]` high and `ui_in[0]` high while releasing reset, then:

```bash
python3 sw/tpload.py -p /dev/ttyUSB0 camera_sync.bin --monitor      # 115,200 baud
```

### c. Permanently, from flash

Build without `RAM=1` and write `camera_sync.bin` to the Pmod's flash with the
[Tiny Tapeout Flasher](https://tinytapeout.com/guides/configure-flash-qspi-pmod/) while the design
is held in reset (Tiqora releases the Pmod pins during reset). Release reset with `ui_in[7]`
low and it runs from flash on every power-up. To see its output through the demo board:
`mpremote exec "import tpboot; tpboot.console()"`.

## When something is wrong

| Symptom | Likely cause |
|---|---|
| no heartbeat | clock or reset not reaching the design, or the wrong project selected |
| HALT goes high immediately | the program ran off the end (flash erased or empty): reprogram it |
| ILLEGAL goes high | the core fetched garbage: try another read latency (step 2), or check the Pmod is on the bidirectional header |
| no `TP>` in boot mode | `ui_in[7]` not high during reset, or TX/RX swapped |
| `TP>` appears but the load fails | baud mismatch: the clock must be baud × 434 (4.17 MHz for 9600, 50 MHz for 115,200) |
| program loads, prints garbage | it changed `UART_DIV`; keep the reset value when using `tpboot.py` |

## Timing

A static timing estimate from the real cell library (`cd test && make timing`, needs a native
Yosys): the slowest register-to-register path is about **6.9 ns** once high-fanout nets are
buffered, against 20 ns at 50 MHz. Wires typically add 30–50 % at this size, which still leaves
about 2× margin. The routed timing report from the `gds` GitHub Actions job is the one to trust.
