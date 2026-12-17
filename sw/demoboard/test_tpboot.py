#!/usr/bin/env python3
"""test_tpboot.py — tpboot.py's UART and boot protocol, tested on a PC.

Runs the real BitBangUart and bootload() from tpboot.py against a simulated
Tiqora boot ROM, in virtual time, with the things that go wrong on a real
demo board:
  * every tick read costs a random 1-15 us (MicroPython overhead, USB IRQs)
  * the chip's baud rate is off by up to +/-2% (the RP's clock generator
    cannot hit 4,166,400 Hz exactly)
  * the microsecond counter wraps every 2^30 us, as MicroPython's does
"""
import bisect, random, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import tpboot

PERIOD = 1 << 30                                    # MicroPython ticks wrap here


class Clock:
    def __init__(self, start, jitter, seed):
        self.t = float(start); self.jitter = jitter; self.rng = random.Random(seed)
    def ticks_us(self):
        self.t += 1 + self.rng.random() * self.jitter
        return int(self.t) % PERIOD
    @staticmethod
    def ticks_add(a, b): return (a + b) % PERIOD
    @staticmethod
    def ticks_diff(a, b): return ((a - b + PERIOD // 2) % PERIOD) - PERIOD // 2


class FakeTiqora:
    """The boot ROM's behaviour, seen from its two pins."""
    def __init__(self, clock, rate_error, reply_sum_error=0, banner=True, after=b"Hi\n",
                 program=None, tick_scale=1.0, capture="good"):
        self.clock = clock
        self.capture, self.cap_edges, self.cap_t0 = capture, [], None   # capture: good, dead, swapped, slow
        self.program, self.tick_scale = program, tick_scale   # program: its 'q' transcript
        self.reset_t, self.tx_free, self.spoken = clock.t, clock.t, False
        self.hz = tpboot.CLOCK_HZ * (1 + rate_error)
        self.bit = 1e6 / (tpboot.BAUD * (1 + rate_error))
        self.frames = []                              # (start time, byte) it transmits
        self.edges_t, self.edges_v = [clock.t], [1]   # what the bridge drove on its TX
        self.cursor = clock.t
        self.got = bytearray()
        self.need = None
        self.sum_error, self.after = reply_sum_error, after
        self.done = False
        if banner: self._send(clock.t + 500, b"TP>")

    def _send(self, t, data):
        t = max(t, self.tx_free)
        for b in data:
            self.frames.append((t, b)); t += 10 * self.bit + 3
        self.tx_free = t

    def tx_pin(self, level):                          # bridge -> chip
        if level != self.edges_v[-1]:
            self.edges_t.append(self.clock.t); self.edges_v.append(level)

    def _level_in(self, t):
        return self.edges_v[bisect.bisect_right(self.edges_t, t) - 1]

    def _ticks(self, t, scale=1.0):
        return int((t - self.reset_t) * self.hz / 1e6 * self.tick_scale * scale)

    def cap_pin(self, level):                         # the bench drives ui_in[4]
        if self.cap_t0 is not None and self.capture != "dead":
            self.cap_edges.append((self.clock.t + 3e6 / self.hz, level))   # three clocks of synchroniser
        self._cap_report()

    def _cap_report(self):
        now = self.clock.t
        if self.cap_t0 is None:
            return
        if len(self.cap_edges) < 2 and now < self.cap_t0 + 2e6:
            return
        out = b""
        scale = 0.9 if self.capture == "slow" else 1.0
        for t, level in self.cap_edges[:2]:
            rising = bool(level) != (self.capture == "swapped")
            dt = (self._ticks(t, scale) - self._ticks(self.cap_t0, scale)) & 0x07FFFFFF
            out += b"cap %s %d\n" % (b"R" if rising else b"F", dt)
        self._send(now + 300, out + b"c done %d\n" % len(self.cap_edges[:2]))
        self.cap_t0, self.cap_edges = None, []

    def _decode(self):
        now = self.clock.t
        self._cap_report()
        while True:
            i = bisect.bisect_right(self.edges_t, self.cursor)
            fall = next((self.edges_t[j] for j in range(i, len(self.edges_t))
                         if self.edges_v[j] == 0 and self.edges_v[j - 1] == 1), None)
            if fall is None or now < fall + 10 * self.bit:
                return
            v = sum(self._level_in(fall + (k + 1.5) * self.bit) << k for k in range(8))
            assert self._level_in(fall + 9.5 * self.bit) == 1, "bridge sent a bad stop bit"
            self.got.append(v); self.cursor = fall + 9.5 * self.bit
            if self.done and self.program is not None:     # the qualification program
                if not self.spoken:                           # it stops announcing at the first byte
                    self.spoken = True
                    self.frames = [f for f in self.frames if f[0] <= now]
                    self.tx_free = min(self.tx_free, now)
                if v == ord("q"):
                    self._send(now + 300, self.program.encode())
                elif v == ord("c"):
                    self.cap_t0, self.cap_edges = now + 300, []
                    self._send(now + 300, b"c ready\n")
                elif v == ord("t"):
                    ticks = int((fall + 9.5 * self.bit - self.reset_t) * self.hz / 1e6 * self.tick_scale)
                    self._send(now + 300, b"t %d\n" % (ticks & 0xFFFFFFFF))
                else:
                    self._send(now + 300, b"? %x\n" % v)
                continue
            if self.need is None and len(self.got) == 4:
                self.need = int.from_bytes(self.got[:4], "little") + 8   # length, image, check word
            if self.need is not None and len(self.got) == self.need and not self.done:
                self.done = True
                image = bytes(self.got[4:-4])
                if int.from_bytes(self.got[-4:], "little") != tpboot.check_word(image):
                    self._send(now + 200, b"?TP>")            # the boot ROM runs nothing
                    return
                s = (sum(image) + self.sum_error) & 255
                self._send(now + 200, bytes([s]) + b"K" + self.after)
                if self.program is not None:            # "QUAL ready" every half second
                    for k in range(4):
                        self._send(now + 2000 + k * 500_000, b"QUAL ready\n")

    def rx_pin(self):                                 # chip -> bridge
        self._decode()
        t = self.clock.t
        i = bisect.bisect_right(self.frames, (t, 256)) - 1   # frames go out in time order
        if i >= 0:
            start, b = self.frames[i]
            k = int((t - start) // self.bit)
            if 0 <= k <= 9:
                return 0 if k == 0 else (1 if k == 9 else (b >> (k - 1)) & 1)
        return 1


def run(image, rate_error=0.0, jitter=15, start=0, seed=1, **chip):
    clk = Clock(start, jitter, seed)
    chip_ = FakeTiqora(clk, rate_error, **chip)
    uart = tpboot.BitBangUart(chip_.tx_pin, chip_.rx_pin, tpboot.BAUD,
                              clk.ticks_us, clk.ticks_add, clk.ticks_diff)
    ok = tpboot.bootload(uart, image, log=lambda *a: None)
    after = bytearray()
    if ok:
        for _ in range(3):
            b = uart.read(100)
            if b is None: break
            after.append(b)
    return ok, bytes(chip_.got[4:-4]), bytes(after)


checks = fails = 0
def check(cond, what):
    global checks, fails
    checks += 1; fails += (not cond)
    print(("  ok    " if cond else "  FAIL  ") + what)

img = bytes((i * 37 + 11) & 255 for i in range(300))
print("=== tpboot.py against a simulated Tiqora boot ROM ===")
ok, got, after = run(img)
check(ok, "a clean load is verified (15 us of jitter per tick read)")
check(got == img, "the chip received all 300 bytes, in order")
check(after == b"Hi\n", "the bridge then relays what the program prints")
for err in (+0.02, -0.02):
    ok, got, _ = run(img, rate_error=err, seed=7)
    check(ok and got == img, f"works with the chip's baud off by {err:+.0%}")
ok, got, _ = run(img, start=PERIOD - 50_000, seed=3)
check(ok and got == img, "works across the 2^30 us tick-counter wrap")
ok, _, _ = run(img, reply_sum_error=1)
check(not ok, "a wrong checksum from the chip is reported as a failure")
ok, _, _ = run(img, banner=False)
check(not ok, "no TP> banner times out cleanly instead of hanging")
payload, s = tpboot.frame_program(b"\x01\x02\x03")
check(payload[:4] == b"\x03\x00\x00\x00" and s == 6, "length is little endian; checksum is the byte sum")
check(payload[4:7] == b"\x01\x02\x03" and payload[7:] == bytes([6, 0, 10, 0]),
      "the image is followed by its check word: sum2 10, sum 6")
check(tpboot.check_word(b"\x02\x01\x03") != tpboot.check_word(b"\x01\x02\x03"),
      "the check word tells swapped bytes apart")
check(tpboot.CLOCK_HZ == 9600 * 434, "chip clock is baud x the UART divider's reset value")

class FakeBench:
    """tpboot.ladder()'s instruments, over FakeTiqora in virtual time."""
    def __init__(self, seed=1, rate_error=0.0, status=(1, 0, 0), heartbeat=True, **chip):
        self.clk = Clock(0, 15, seed)
        self.rate_error, self._status, self.hb_alive, self.chip_args = rate_error, status, heartbeat, chip
        self.ticks_us, self.ticks_diff = self.clk.ticks_us, Clock.ticks_diff
    def sleep_ms(self, ms):
        self.clk.t += ms * 1000
    def start(self, boot, clock_hz):
        self.chip = FakeTiqora(self.clk, self.rate_error, **self.chip_args)
        return tpboot.BitBangUart(self.chip.tx_pin, self.chip.rx_pin, tpboot.BAUD,
                                  self.clk.ticks_us, self.clk.ticks_add, self.clk.ticks_diff)
    def status(self):
        return self._status
    def capture_pin(self, level):
        self.clk.ticks_us()
        self.chip.cap_pin(level)
    def heartbeat(self):
        self.clk.ticks_us()
        if not self.hb_alive:
            return 0
        return int((self.clk.t - self.chip.reset_t) * self.chip.hz / 1e6) >> tpboot.HEARTBEAT_BIT & 1


def climb(**kw):
    kw.setdefault("program", tpboot.QUAL_EXPECT)
    kw.setdefault("after", b"")
    lines = []
    res = tpboot.ladder(FakeBench(**kw), img, log=lambda *a: None)
    ok = tpboot.report(res, log=lines.append)
    return ok, res, "\n".join(lines)


def stopped_at(res):
    bad = [r for r in res if not r[1]]
    return bad[0][0] if bad else None


print("\n=== tpboot.py bring-up ladder against a simulated demo board ===")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "fpga", "basys3"))
import qualify
check(tpboot.QUAL_EXPECT == qualify.QUAL_EXPECT, "the ladder expects exactly fpga/basys3/qualify.py's QUAL_EXPECT")
check(tpboot.RUNGS == tuple(r for r in tpboot.RUNGS if r in tpboot.HINTS) and len(tpboot.HINTS) == len(tpboot.RUNGS),
      "every rung has a likely-cause hint")
N = len(tpboot.RUNGS)
ok, res, text = climb()
check(ok and [r[0] for r in res] == list(tpboot.RUNGS), f"a good chip passes all {N} rungs, in order")
check(f"BRING-UP PASSED: {N} of {N}" in text, "and the report says so")
cap = dict((r[0], r[2]) for r in res).get("capture", "")
check("rising then falling" in cap, "the capture rung sees a rising then a falling edge: " + cap)
clock = dict((r[0], r[2]) for r in res).get("clock", "")
check("chip clock 4.166" in clock, "the clock rung measures 4.166 MHz from the heartbeat: " + clock.split(": ")[-1])
good = sum(climb(rate_error=e, seed=sd)[0] for e in (+0.008, -0.008) for sd in range(1, 5))
check(good == 8, f"a chip clocked 0.8% fast or slow passes, 4 jitter seeds each ({good} of 8)")
ok, res, _ = climb(rate_error=+0.02, seed=5)
check(stopped_at(res) == "clock", "a chip clocked 2% fast stops at clock, before garbled text can mislead")
ok, res, text = climb(status=(0, 0, 0))
check(not ok and stopped_at(res) == "pins" and len(res) == 1, "TX low in reset: stops at pins, nothing else tried")
check("skipped" in text and "likely cause: TX low" in text, "the report marks the rest skipped and gives the pins hint")
ok, res, _ = climb(status=(1, 0, 1))
check(stopped_at(res) == "pins", "ILLEGAL high in reset: stops at pins")
ok, res, _ = climb(banner=False)
check(stopped_at(res) == "bootrom", "no TP>: stops at bootrom")
ok, res, _ = climb(heartbeat=False)
check(stopped_at(res) == "clock" and "never toggled" in res[-1][2], "a dead heartbeat: stops at clock")
ok, res, _ = climb(reply_sum_error=1)
check(stopped_at(res) == "load", "a wrong checksum from the chip: stops at load")
ok, res, _ = climb(program=tpboot.QUAL_EXPECT.replace("ram Y", "ram N"))
check(stopped_at(res) == "program" and "line 9: expected 'ram Y', got 'ram N'" in res[-1][2],
      "'ram N' in the transcript: stops at program, naming line 9")
ok, res, _ = climb(program=tpboot.QUAL_EXPECT[:40])
check(stopped_at(res) == "program" and "timed out" in res[-1][2], "a transcript that stops early: stops at program (timed out)")
ok, res, _ = climb(tick_scale=0.9)
check(stopped_at(res) == "timebase" and len(res) == tpboot.RUNGS.index("timebase") + 1,
      "timestamps 10% slow against the board's clock: stops at timebase")
ok, res, text = climb(capture="dead")
check(stopped_at(res) == "capture" and "likely cause: no events" in text, "ui_in[4] never reaches the chip: stops at capture, with its hint")
ok, res, _ = climb(capture="swapped")
check(stopped_at(res) == "capture", "rising and falling edges reported the wrong way round: stops at capture")
ok, res, _ = climb(capture="slow")
check(stopped_at(res) == "capture" and "apart" in res[-1][2], "capture timestamps 10% slow: stops at capture, naming the spacing")

print(f"\n{checks} checks, {fails} failures")
sys.exit(1 if fails else 0)
