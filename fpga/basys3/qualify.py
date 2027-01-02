#!/usr/bin/env python3
"""qualify.py — qualify a real Basys 3 running Tiqora, in one command.

Load the qualification bitstream (build/qualify/tiqora_basys3_qualify.bit,
from `make bit-open-qualify` or `make bit-qualify`), then:

    python3 qualify.py -p /dev/ttyUSB1                 # Linux / WSL2 with usbipd
    python3 qualify.py -p COM5                         # Windows
    python3 qualify.py -p /dev/ttyUSB1 --program build/qualify/tiqora_basys3_qualify.bit
                                                       # load it first with openFPGALoader

It talks to sw/examples/basys3_qualify.c on the board's USB serial port:

  1. link     the program answers 't' (if not, press BTNC and run again)
  2. checks   'q' prints a fixed transcript: C start-up (.data, .bss, the
              stack, multiply and divide helpers, an indirect call), the
              external RAM path, Xpulse wait, the event queue, a 5-pulse
              deadline train with the sticky LATE flag clear. It must equal
              QUAL_EXPECT character for character; tb_basys3.sv
              (+MODE=qualify) holds the RTL to the same text.
  3. clock    two 't' readings --seconds apart, timed by this computer's
              clock: the board's timebase must run at 50 MHz within --tol
              (catches a wrong clock divider or a wrong bitstream)

It writes a report (default qualify_report.md: date, port, bitstream SHA-256,
the whole transcript, each verdict) and exits 0 only if every step passed.
Nothing here is measured until you run it on a board: the report says so.

    python3 qualify.py --selftest      # the checker against a simulated board,
                                       # good and broken (no hardware needed)
    python3 qualify.py --expect        # print QUAL_EXPECT (used by make sim-qualify)

Needs pyserial (pip install pyserial) for a real board.
"""
import argparse, datetime, hashlib, os, re, subprocess, sys, time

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
CLOCK_HZ = 50_000_000


class Link:
    """Line I/O over any object with write(bytes) and read(n) -> bytes."""

    def __init__(self, port, clock=time.monotonic):
        self.port, self.clock, self.buf = port, clock, b""

    def send(self, b):
        self.port.write(b)

    def line(self, timeout):
        end = self.clock() + timeout
        while b"\n" not in self.buf:
            if self.clock() > end:
                return None
            self.buf += self.port.read(64)
        ln, self.buf = self.buf.split(b"\n", 1)
        return ln.decode("ascii", "replace") + "\n"

    def drain(self, quiet=0.3):
        end = self.clock() + quiet
        while self.clock() < end:
            self.buf += self.port.read(64)
        self.buf = b""

    def tick(self):
        """Send 't'; return (host time at the send, board timebase) or None."""
        h = self.clock()
        self.send(b"t")
        for _ in range(4):                    # skip any "QUAL ready" still queued
            ln = self.line(2.0)
            if ln is None:
                return None
            m = re.fullmatch(r"t (\d+)\n", ln)
            if m:
                return h, int(m.group(1))
        return None


def qualify(link, seconds=5.0, tol=0.01, sleep=time.sleep):
    """Run the three steps. Returns (passed, results, transcript)."""
    results, transcript = [], ""
    link.drain()
    first = link.tick()
    results.append(("link: the board answers 't'", first is not None,
                    "no answer: is the qualification bitstream loaded? press BTNC" if first is None else ""))
    if first is None:
        return False, results, transcript

    link.send(b"q")
    end_ok = False
    for _ in range(QUAL_EXPECT.count("\n") + 4):
        ln = link.line(5.0)
        if ln is None:
            break
        transcript += ln
        if ln == "done\n":
            end_ok = True
            break
    same = transcript == QUAL_EXPECT
    why = ""
    if not same:
        want = QUAL_EXPECT.splitlines(True)
        got = transcript.splitlines(True)
        for i in range(max(len(want), len(got))):
            w = want[i] if i < len(want) else "(nothing)"
            g = got[i] if i < len(got) else ("(timed out)" if not end_ok else "(nothing)")
            if w != g:
                why = f"line {i + 1}: expected {w.strip()!r}, got {g.strip()!r}"
                break
    results.append(("checks: the 'q' transcript equals QUAL_EXPECT", same, why))

    a = link.tick()
    sleep(seconds)
    b = link.tick()
    if a is None or b is None:
        results.append(("clock: timebase rate", False, "a 't' reading went unanswered"))
    else:
        ticks = (b[1] - a[1]) & 0xFFFF_FFFF
        rate = ticks / (b[0] - a[0])
        ok = abs(rate / CLOCK_HZ - 1) <= tol
        results.append((f"clock: timebase at {CLOCK_HZ / 1e6:g} MHz within {tol * 100:g}%", ok,
                        f"{rate / 1e6:.4f} MHz measured over {b[0] - a[0]:.3f} s ({ticks} ticks)"))
    return all(r[1] for r in results), results, transcript


def report(path, passed, results, transcript, port, bit):
    sha = "not given"
    if bit and os.path.exists(bit):
        sha = hashlib.sha256(open(bit, "rb").read()).hexdigest()
    lines = [
        "# Tiqora on a Basys 3: board qualification",
        "",
        f"- Date: {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- Port: {port}",
        f"- Bitstream: {bit or 'not given'} (SHA-256 {sha})",
        "- Source: measured on this board by fpga/basys3/qualify.py",
        "",
        "| Step | Result | Detail |",
        "|---|---|---|",
    ]
    for name, ok, why in results:
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {why} |")
    lines += ["", "Transcript of 'q':", "", "```", transcript.rstrip("\n"), "```", "",
              f"**{'QUALIFICATION PASSED' if passed else 'QUALIFICATION FAILED'}**", ""]
    with open(path, "w") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------
# Self-test: a simulated board, good and broken
# ---------------------------------------------------------------------

class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.001          # every look at the clock costs a millisecond
        return self.t

    def sleep(self, s):
        self.t += s


class FakeBoard:
    """basys3_qualify.c as a Python object, with knobs to break it."""

    def __init__(self, clock, hz=CLOCK_HZ, text=QUAL_EXPECT, silent=False, cut=False):
        self.clock, self.hz, self.text, self.silent, self.cut = clock, hz, text, silent, cut
        self.out = b"QUAL ready\nQUAL ready\n"

    def write(self, b):
        if self.silent:
            return
        for c in b.decode():
            if c == "t":
                self.out += f"t {int(self.clock.t * self.hz) & 0xFFFF_FFFF}\n".encode()
            elif c == "q":
                self.out += (self.text[: len(self.text) // 2] if self.cut else self.text).encode()
            else:
                self.out += f"? {ord(c):x}\n".encode()

    def read(self, n):
        self.clock.t += 0.0005
        d, self.out = self.out[:n], self.out[n:]
        return d


def selftest():
    fails = 0

    def case(name, want_pass, want_fail_step=None, **knobs):
        nonlocal fails
        clk = FakeClock()
        ok, res, _ = qualify(Link(FakeBoard(clk, **knobs), clock=clk), seconds=5.0, sleep=clk.sleep)
        good = ok == want_pass and (want_fail_step is None
                                    or any(not r[1] and r[0].startswith(want_fail_step) for r in res))
        fails += not good
        print(f"  {'ok  ' if good else 'FAIL'}  {name}")

    print("\n=== qualify.py self-test (simulated board) ===\n")
    case("a good board passes", True)
    case("a silent port fails at the link step", False, "link", silent=True)
    case("one wrong character in the transcript fails the checks",
         False, "checks", text=QUAL_EXPECT.replace("fib 144", "fib 143"))
    case("a late deadline (late N) fails the checks",
         False, "checks", text=QUAL_EXPECT.replace("late Y", "late N"))
    case("a transcript cut short fails the checks", False, "checks", cut=True)
    case("an undivided 100 MHz clock fails the clock step", False, "clock", hz=100_000_000)
    case("a clock 2% slow fails the clock step", False, "clock", hz=49_000_000)
    case("a clock 0.2% off passes (USB latency, crystal)", True, hz=50_100_000)
    print(f"\n{8 - fails} of 8 cases right")
    print("QUALIFY SELF-TEST PASSED" if fails == 0 else "QUALIFY SELF-TEST FAILED")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-p", "--port")
    ap.add_argument("--bit", help="the bitstream on the board, for the report's hash")
    ap.add_argument("--program", metavar="BIT", help="load BIT with openFPGALoader first")
    ap.add_argument("--seconds", type=float, default=5.0, help="clock check duration")
    ap.add_argument("--tol", type=float, default=0.01, help="clock tolerance (0.01 = 1%%)")
    ap.add_argument("--report", default="qualify_report.md")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--expect", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.expect:
        sys.stdout.write(QUAL_EXPECT)
        return 0
    if not a.port:
        ap.error("--port is required")
    if a.program:
        subprocess.run(["openFPGALoader", "-b", "basys3", a.program], check=True)
        time.sleep(1.0)
    import serial
    with serial.Serial(a.port, 115200, timeout=0.05) as s:
        passed, results, transcript = qualify(Link(s), a.seconds, a.tol)
    for name, ok, why in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}{'  (' + why + ')' if why else ''}")
    report(a.report, passed, results, transcript, a.port, a.bit or a.program)
    print(f"\nreport: {a.report}")
    print("QUALIFICATION PASSED" if passed else "QUALIFICATION FAILED")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
