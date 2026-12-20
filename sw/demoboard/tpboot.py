# tpboot.py — program and talk to Tiqora through the demo board's own USB-C
# port. No USB-UART adapter, no flasher. Runs ON the Tiny Tapeout demo board
# (MicroPython + the ttboard SDK that ships on it).
#
# From your PC:
#     pip install mpremote
#     mpremote cp sw/demoboard/tpboot.py :tpboot.py
#     mpremote cp app.bin :app.bin                        # built with: make RAM=1
#     mpremote exec "import tpboot; tpboot.load('app.bin')"
# or, for a program already in flash, just watch its serial output:
#     mpremote exec "import tpboot; tpboot.console()"
# or, on a new chip, climb the bring-up ladder (see bringup() below):
#     make -C sw demoboard && mpremote cp sw/qualify_demoboard.bin :qualify.bin
#     mpremote exec "import tpboot; tpboot.bringup('qualify.bin')"
#
# How: the demo board's RP2350 drives Tiqora's ui_in pins and reads its
# uo_out pins, so it can act as the serial cable itself. It bit-bangs the
# UART on ui_in[3] (Tiqora RX) and uo_out[4] (Tiqora TX) at 9600 baud,
# a rate MicroPython can time reliably. Rather than change anything on the
# chip, it CLOCKS Tiqora at 9600 x 434 = 4.17 MHz: the chip's UART divider
# resets to 434 clocks per bit, so the chip ends up at exactly 9600 baud.
#
# Trade-off: your program runs at 4.17 MHz, not 50. Everything is 12x slower
# and time constants in your code scale with the clock. For full speed, use a
# 3.3 V USB-UART adapter and sw/tpload.py at 115,200 baud with a 50 MHz clock.
#
# Programs must keep UART_DIV at its reset value (434) for this bridge.
#
# Status: the protocol and bit timing are tested on a PC against a simulated
# chip with timing jitter (sw/demoboard/test_tpboot.py). It has not yet been
# run on a real board, because there is no Tiqora silicon yet.

import time

PROJECT = "tt_um_normansrule_tiqora"
BAUD = 9600
UART_DIV = 434                       # Tiqora's reset value
CLOCK_HZ = BAUD * UART_DIV           # 4,166,400 Hz
LATENCY = 1                          # QSPI read latency strap, ui_in[2:0]


class BitBangUart:
    """8N1 UART on two plain GPIOs, timed with the microsecond tick counter."""

    def __init__(self, tx, rx, baud, ticks_us, ticks_add, ticks_diff,
                 irq_off=None, irq_on=None):
        self.tx, self.rx = tx, rx
        self.bit = 1_000_000 / baud
        self.ticks_us, self.ticks_add, self.ticks_diff = ticks_us, ticks_add, ticks_diff
        self.irq_off = irq_off or (lambda: 0)
        self.irq_on = irq_on or (lambda s: None)
        self.tx(1)

    def _until(self, t):
        while self.ticks_diff(t, self.ticks_us()) > 0:
            pass

    def write(self, data):
        for b in data:
            state = self.irq_off()
            t0 = self.ticks_us()
            frame = [0] + [(b >> i) & 1 for i in range(8)] + [1]
            for i, level in enumerate(frame):
                self.tx(level)
                self._until(self.ticks_add(t0, int((i + 1) * self.bit)))
            self.irq_on(state)

    def read(self, timeout_ms):
        """One byte, or None if nothing starts within timeout_ms."""
        start = self.ticks_us()
        limit = timeout_ms * 1000
        while self.rx():                                   # wait for the start bit
            if self.ticks_diff(self.ticks_us(), start) > limit:
                return None
        state = self.irq_off()
        t0 = self.ticks_us()
        self._until(self.ticks_add(t0, int(self.bit / 2)))
        if self.rx():                                      # a glitch, not a start bit
            self.irq_on(state)
            return self.read(timeout_ms)
        value = 0
        for i in range(8):
            self._until(self.ticks_add(t0, int((i + 1.5) * self.bit)))
            value |= (self.rx() & 1) << i
        self._until(self.ticks_add(t0, int(9.5 * self.bit)))   # into the stop bit
        self.irq_on(state)
        return value


def check_word(image):
    """The boot ROM's check: (sum2 mod 2^16) << 16 | (sum mod 2^16), where sum
    adds the bytes and sum2 the running sums (as sw/tpload.py)."""
    s1 = s2 = 0
    for b in image:
        s1 = (s1 + b) & 0xFFFF
        s2 = (s2 + s1) & 0xFFFF
    return (s2 << 16) | s1


def frame_program(image):
    n = len(image)
    c = check_word(image)
    return (bytes([n & 255, (n >> 8) & 255, (n >> 16) & 255, (n >> 24) & 255]) + image
            + bytes([c & 255, (c >> 8) & 255, (c >> 16) & 255, (c >> 24) & 255]), sum(image) & 255)


def bootload(uart, image, log=print):
    """Talk to Tiqora's boot ROM. Returns True if the chip verified the load."""
    seen = b""
    while not seen.endswith(b"TP>"):
        c = uart.read(3000)
        if c is None:
            log("no TP> from the chip: is it selected, clocked, and strapped for boot?")
            return False
        seen += bytes([c])
    payload, want = frame_program(image)
    log("bootloader ready, sending %d bytes (about %d s at %d baud)"
        % (len(image), len(payload) * 10 // BAUD + 1, BAUD))
    uart.write(payload)
    got_sum, got_k = uart.read(2000), uart.read(2000)
    if got_sum == ord("?") and got_k == ord("T"):
        log("load failed: the image arrived corrupted; the chip did not run it and is back at TP>")
        return False
    if got_k != ord("K") or got_sum != want:
        log("load failed: chip answered %r %r, expected checksum %d and K" % (got_sum, got_k, want))
        return False
    log("verified; running from 0x1000_0000")
    return True


# ---------------------------------------------------------------- bring-up ladder
#
# bringup() checks a new chip one rung at a time, using nothing but the demo
# board, and stops at the first rung that fails with the likely cause. Each
# rung needs the ones below it, the way a bring-up plan is written:
#
#   pins      clocked and held in reset: TX idles high, HALT and ILLEGAL
#             low                             (power, reset, the project mux)
#   bootrom   "TP>" arrives                   (chip -> board UART, boot ROM)
#   clock     HEARTBEAT (uo_out[7], timebase bit 23) toggles every 2^23
#             clocks: its period gives the clock the chip really receives
#   load      the qualification program goes in; byte sum and K come back
#                                             (board -> chip UART, QSPI RAM writes)
#   program   it prints QUAL ready; 'q' gives QUAL_EXPECT exactly
#                                             (CPU, C runtime, RAM, Xpulse, deadlines)
#   timebase  two 't' readings TIMEBASE_S apart: the chip's clock, from its
#             own timestamps, against the board's microsecond counter
#   capture   'c', then the board drives ui_in[4] high and, CAPTURE_HOLD_MS
#             later, low: two events come back, rising then falling, stamped
#             the board's own hold time apart (the capture path and the queue)
#
# The same ladder runs against the RTL in test/tb_demoboard.sv (make -C test
# demoboard), and against a simulated board in test_tpboot.py, good and broken.

# fpga/basys3/qualify.py's QUAL_EXPECT, copied because this file runs on the
# board; test_tpboot.py fails if the two ever differ.
QUAL_EXPECT = (
    "QUAL 1\n"
    "data 42\n"
    "bss 0\n"
    "mul -69104\n"
    "div -22\n"
    "mod -2\n"
    "fib 144\n"
    "fn 42\n"
    "ram Y\n"
    "wait Y\n"
    "mark Y\n"
    "train Y\n"
    "late Y\n"
    "done\n"
)
HEARTBEAT_BIT = 23
CLOCK_TOL = 0.01          # test_tpboot.py: long replies read cleanly to +/-1 %, not always at 1.5 %
TIMEBASE_S = 2

CAPTURE_PIN = 4           # ui_in[4]: capture channel 4 (sw/examples/basys3_qualify.c CAP_CH)
CAPTURE_HOLD_MS = 50
CAPTURE_SLACK_US = 200    # pin-write and polling latency on the board, either side

RUNGS = ("pins", "bootrom", "clock", "load", "program", "timebase", "capture")
HINTS = {
    "pins": "TX low, or HALT/ILLEGAL high, straight out of reset: the project is not selected "
            "(check the shuttle has it), reset or power is not reaching it, or the boot strap "
            "ui_in[7] was not high during reset",
    "bootrom": "no TP>: the chip is not clocked, TX/RX are swapped, or the boot strap ui_in[7] "
               "was low during reset",
    "clock": "the heartbeat period is off: the clock reaching the chip is not the one requested "
             "(PWM limits, the wrong clock pin); the bit-banged UART reads long replies reliably only within 1 %",
    "load": "the load failed: a corrupted transfer means baud or timing trouble on ui_in[3]; "
            "a wrong checksum means RAM writes failed: check the QSPI Pmod is on the uio header",
    "program": "the program ran wrong: 'ram N' or no output points at the QSPI RAM path "
               "(try read latency 2, ui_in[2:0]); wait/mark/train/late point at the timing unit",
    "timebase": "the chip's own timestamps disagree with the board's clock: the timebase or the "
                "clock source is wrong",
    "capture": "no events, or the wrong ones: ui_in[4] is not reaching the chip, or the capture path "
               "(synchroniser, edge select, event queue) is wrong; events in order but spaced wrong "
               "point at the timestamps",
}


def _first_difference(want, got, finished):
    w_lines, g_lines = want.splitlines(True), got.splitlines(True)
    for i in range(max(len(w_lines), len(g_lines))):
        w = w_lines[i] if i < len(w_lines) else "(nothing)"
        g = g_lines[i] if i < len(g_lines) else ("(nothing)" if finished else "(timed out)")
        if w != g:
            return "line %d: expected %r, got %r" % (i + 1, w.strip(), g.strip())
    return ""


def _line(uart, timeout_ms):
    s = ""
    while not s.endswith("\n"):
        c = uart.read(timeout_ms)
        if c is None:
            return None
        s += chr(c)
    return s


def _tick(uart, bench):
    """Send 't'; return (board microseconds at the send, chip timebase) or None."""
    t = bench.ticks_us()
    uart.write(b"t")
    for _ in range(4):                     # skip QUAL ready lines still on their way
        ln = _line(uart, 2000)
        if ln is None:
            return None
        if ln.startswith("t ") and ln[2:-1].isdigit():
            return t, int(ln[2:-1])
    return None


def _heartbeat_half_us(bench, clock_hz):
    """Microseconds between two heartbeat edges, or None if it does not toggle."""
    half = (1 << HEARTBEAT_BIT) * 1_000_000 / clock_hz
    limit = int(2.5 * half)
    start = bench.ticks_us()
    level = bench.heartbeat()
    edges = []
    while len(edges) < 2:
        now = bench.ticks_us()
        if bench.ticks_diff(now, start) > limit * (len(edges) + 1):
            return None
        v = bench.heartbeat()
        if v != level:
            level = v
            edges.append(now)
    return bench.ticks_diff(edges[1], edges[0])


def ladder(bench, image, clock_hz=CLOCK_HZ, log=print):
    """Climb the ladder on `bench` (see DemoBench). Returns a list of
    (rung, passed, detail); rungs above the first failure are not tried."""
    results = []

    def rung(name, ok, detail):
        results.append((name, ok, detail))
        log("%-9s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
        return ok

    uart = bench.start(boot=True, clock_hz=clock_hz)
    tx, halt, illegal = bench.status()
    if not rung("pins", tx == 1 and halt == 0 and illegal == 0,
                "TX %d, HALT %d, ILLEGAL %d (want 1, 0, 0)" % (tx, halt, illegal)):
        return results

    seen = b""
    while not seen.endswith(b"TP>"):
        c = uart.read(3000)
        if c is None:
            break
        seen += bytes([c])
    if not rung("bootrom", seen.endswith(b"TP>"), "got %r" % seen[-16:]):
        return results

    half = _heartbeat_half_us(bench, clock_hz)
    want = (1 << HEARTBEAT_BIT) * 1_000_000 / clock_hz
    if half is None:
        rung("clock", False, "HEARTBEAT (uo_out[7]) never toggled")
        return results
    hz = (1 << HEARTBEAT_BIT) * 1_000_000 / half
    if not rung("clock", abs(hz - clock_hz) <= CLOCK_TOL * clock_hz,
                "heartbeat half-period %d us: chip clock %.4f MHz, requested %.4f MHz"
                % (half, hz / 1e6, clock_hz / 1e6)):
        return results

    payload, want_sum = frame_program(image)
    uart.write(payload)
    got_sum, got_k = uart.read(2000), uart.read(2000)
    if not rung("load", got_k == ord("K") and got_sum == want_sum,
                "%d bytes; chip answered %r %r, expected %d and 'K'"
                % (len(image), got_sum, got_k, want_sum)):
        return results

    ready = _line(uart, 3000)
    while ready is not None and ready != "QUAL ready\n":
        ready = _line(uart, 3000)
    transcript, finished = "", False
    if ready is not None:
        uart.write(b"q")
        for _ in range(QUAL_EXPECT.count("\n") + 4):
            ln = _line(uart, 5000)
            if ln is None:
                break
            if ln == "QUAL ready\n" and not transcript:
                continue
            transcript += ln
            if ln == "done\n":
                finished = True
                break
    if not rung("program", transcript == QUAL_EXPECT,
                "no QUAL ready" if ready is None else
                (_first_difference(QUAL_EXPECT, transcript, finished) or "%d lines exact" % transcript.count("\n"))):
        return results

    a = _tick(uart, bench)
    bench.sleep_ms(TIMEBASE_S * 1000)
    b = _tick(uart, bench)
    if a is None or b is None:
        rung("timebase", False, "no answer to 't'")
        return results
    us = bench.ticks_diff(b[0], a[0])
    hz = ((b[1] - a[1]) & 0xFFFFFFFF) * 1_000_000 / us
    if not rung("timebase", abs(hz - clock_hz) <= CLOCK_TOL * clock_hz,
                "%d ticks in %d us: %.4f MHz, requested %.4f MHz" % ((b[1] - a[1]) & 0xFFFFFFFF, us, hz / 1e6, clock_hz / 1e6)):
        return results

    ok, detail = _capture(uart, bench, clock_hz)
    rung("capture", ok, detail)
    return results


def _capture(uart, bench, clock_hz):
    """'c', then a pulse on ui_in[4]: (passed, detail). The chip prints nothing while the
    board drives the pin (the bit-banged UART is not listening then); the two events wait
    in the hardware queue and come back afterwards."""
    bench.capture_pin(0)
    sent = bench.ticks_us()
    uart.write(b"c")
    ln = _line(uart, 2000)
    while ln is not None and ln != "c ready\n":
        ln = _line(uart, 2000)
    if ln is None:
        return False, "no 'c ready'"
    ready = bench.ticks_us()
    bench.sleep_ms(10)
    rise = bench.ticks_us()
    bench.capture_pin(1)
    bench.sleep_ms(CAPTURE_HOLD_MS)
    fall = bench.ticks_us()
    bench.capture_pin(0)
    lines = []
    for _ in range(6):
        ln = _line(uart, 3000)
        if ln is None:
            break
        lines.append(ln)
        if ln.startswith("c done"):
            break
    ev = [(ln[4], int(ln[6:-1])) for ln in lines if ln.startswith("cap ") and ln[4] in "RF" and ln[6:-1].isdigit()]
    if [e[0] for e in ev] != ["R", "F"] or len(lines) != 3:
        return False, "expected a rising then a falling event, got %r" % "".join(lines)[:60]
    per_us = clock_hz / 1e6
    lo = (bench.ticks_diff(rise, ready) - CAPTURE_SLACK_US) * per_us * (1 - CLOCK_TOL)
    hi = (bench.ticks_diff(rise, sent) + CAPTURE_SLACK_US) * per_us * (1 + CLOCK_TOL)
    if not lo <= ev[0][1] <= hi:
        return False, "rising edge stamped %d ticks after 'c ready', expected %d to %d" % (ev[0][1], lo, hi)
    held = bench.ticks_diff(fall, rise)
    want = held * per_us
    if abs((ev[1][1] - ev[0][1]) - want) > CLOCK_TOL * want + CAPTURE_SLACK_US * per_us:
        return False, "edges stamped %d ticks apart, the board held the pin %d us (%d ticks)" % (
            ev[1][1] - ev[0][1], held, want)
    return True, "rising then falling, stamped %d ticks apart for a %d us pulse" % (ev[1][1] - ev[0][1], held)


def report(results, log=print):
    """The ladder as a table, the first failure's likely cause, and the verdict."""
    done = {r[0]: r for r in results}
    log("")
    log("rung      result   detail")
    for name in RUNGS:
        r = done.get(name)
        if r is None:
            log("%-9s %-8s %s" % (name, "skipped", "needs every rung below it"))
        else:
            log("%-9s %-8s %s" % (name, "PASS" if r[1] else "FAIL", r[2]))
    failed = [r for r in results if not r[1]]
    if failed:
        log("")
        log("likely cause: " + HINTS[failed[0][0]])
    ok = len(results) == len(RUNGS) and not failed
    log("")
    log("BRING-UP %s: %d of %d rungs passed" % ("PASSED" if ok else "STOPPED",
                                              sum(1 for r in results if r[1]), len(RUNGS)))
    return ok


class DemoBench:
    """The ladder's instruments on a Tiny Tapeout demo board."""

    def __init__(self):
        from ttboard.demoboard import DemoBoard
        from ttboard.pins.gpio_map import GPIOMap
        import machine
        self.machine, self.map = machine, GPIOMap
        self.tt = DemoBoard.get()
        self.ticks_us, self.ticks_diff = time.ticks_us, time.ticks_diff
        self.sleep_ms = time.sleep_ms

    def _in(self, name):
        return self.machine.Pin(getattr(self.map, name), self.machine.Pin.IN).value

    def start(self, boot, clock_hz):
        tt, machine = self.tt, self.machine
        getattr(tt.shuttle, PROJECT).enable()
        tt.reset_project(True)
        tt.ui_in.value = (0x80 if boot else 0) | 0x08 | LATENCY
        tt.clock_project_PWM(clock_hz)
        tx = machine.Pin(self.map.UI_IN3, machine.Pin.OUT)
        rx = self._in("UO_OUT4")
        self.heartbeat, self._halt, self._illegal = self._in("UO_OUT7"), self._in("UO_OUT5"), self._in("UO_OUT6")
        self.capture_pin = machine.Pin(getattr(self.map, "UI_IN%d" % CAPTURE_PIN), machine.Pin.OUT).value
        self.capture_pin(0)
        uart = BitBangUart(tx.value, rx, BAUD, time.ticks_us, time.ticks_add,
                           time.ticks_diff, machine.disable_irq, machine.enable_irq)
        time.sleep_ms(2)                     # clocked, still in reset: outputs at their reset values
        self._status = (rx(), self._halt(), self._illegal())
        tt.reset_project(False)              # the boot ROM sends TP> almost at once
        return uart

    def status(self):
        """(TX, HALT, ILLEGAL) as sampled at the end of reset."""
        return self._status


def bringup(path):
    """Climb the bring-up ladder with the program built by `make -C sw demoboard`."""
    image = open(path, "rb").read()
    return report(ladder(DemoBench(), image))


def _board(boot):
    from ttboard.demoboard import DemoBoard
    from ttboard.pins.gpio_map import GPIOMap
    import machine
    tt = DemoBoard.get()
    getattr(tt.shuttle, PROJECT).enable()
    tt.reset_project(True)
    tt.ui_in.value = (0x80 if boot else 0) | 0x08 | LATENCY   # boot strap, RX idle, latency
    tt.clock_project_PWM(CLOCK_HZ)
    tx = machine.Pin(GPIOMap.UI_IN3, machine.Pin.OUT)
    rx = machine.Pin(GPIOMap.UO_OUT4, machine.Pin.IN)
    uart = BitBangUart(tx.value, rx.value, BAUD, time.ticks_us, time.ticks_add,
                       time.ticks_diff, machine.disable_irq, machine.enable_irq)
    time.sleep_ms(2)            # RAM needs 150 us after power-up; be generous
    tt.reset_project(False)
    return uart


def _monitor(uart, seconds):
    import sys
    idle_since = time.ticks_ms()
    while seconds is None or time.ticks_diff(time.ticks_ms(), idle_since) < seconds * 1000:
        b = uart.read(200)
        if b is not None:
            sys.stdout.write(chr(b))
            idle_since = time.ticks_ms()


def load(path, monitor_seconds=None):
    """Send a RAM-linked program (make RAM=1) and show what it prints."""
    image = open(path, "rb").read()
    uart = _board(boot=True)
    if bootload(uart, image):
        _monitor(uart, monitor_seconds)


def console(monitor_seconds=None):
    """Run the program in flash and show what it prints."""
    _monitor(_board(boot=False), monitor_seconds)
