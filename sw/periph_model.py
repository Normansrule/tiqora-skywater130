#!/usr/bin/env python3
"""periph_model.py — reference model of the watchdog and the two PWM channels
(TIQORA_PERIPH_PLUS, docs/PERIPH.md), written from the register contract in
docs/PERIPH.md, not from the RTL.

It predicts, clock by clock, what the output pins uo_out[7:0] show, given the
stores software makes to the peripheral registers:

    python3 sw/periph_model.py                 the model's own self-test
    python3 sw/periph_model.py TRACE           check a trace from test/tb_periph.sv

A trace has one line per event, numbered by clock edge from the first edge
after the external reset is released:

    W <edge> <offset> <data>   a store to 0x3000_0000 + offset at that edge
    P <edge> <uo_out>          uo_out just before that edge (logged on change)
    R <edge>                   the chip's internal reset rose at that edge
                               (a watchdog bite; compared, never used as input)
    E <edge>                   the last edge of the trace

Which pins the model can predict: a pin in GPIO mode (GPIO_SEL bit 0) shows
GPIO_OUT; a pin in function mode with a PWM channel routed to it shows the
channel; and the clock after any reset edge every pin is at its reset
function value, 0x10 for the whole port (only UART TX, pin 4, idles high).
Other function pins (UART TX, triggers, HALT, ...) are left alone.
"""
import sys

KEY = 0xA5
TOBASE = 11
BITE = 15
UO_RESET = 0x10


class Watchdog:
    """Contract: disabled at reset (TO 15). Writing EN starts a count of core
    clocks from zero; a kick with the key restarts it. When 2^(11+TO) clocks
    have passed since the start or the last kick (or at once on a wrong key)
    the chip's reset is held for BITE clocks, beginning the clock after."""

    def __init__(self):
        self.running = False
        self.fired = False
        self.to = 15
        self.since = 0           # clocks since the start or the last kick
        self.biting = 0          # clocks of chip reset still to come

    def edge(self, ctrl=None, kick=None):
        """One clock edge. ctrl/kick: the value stored this edge, or None.
        Returns True if the chip's reset is held during this edge."""
        holding = self.biting > 0
        if holding:
            self.biting -= 1
            self.running, self.to, self.since = False, 15, 0
            return True
        timeout = 1 << (TOBASE + self.to)
        if self.running and (self.since >= timeout or (kick is not None and (kick & 0xFF) != KEY)):
            self.biting, self.fired = BITE, True
            return False
        was_running = self.running
        if ctrl is not None:
            if ctrl & 2:
                self.fired = False
            if not was_running:
                self.to = (ctrl >> 4) & 15
            if ctrl & 1:
                self.running = True
        if not was_running or (kick is not None and (kick & 0xFF) == KEY):
            self.since = 0
        else:
            self.since += 1
        return False

    def ctrl_value(self):
        return (self.to << 4) | (int(self.fired) << 1) | int(self.running)


class Channel:
    def __init__(self):
        self.top = self.duty = 0           # what software last wrote
        self.cur_top = self.cur_duty = 0   # the period in progress
        self.pos = 0                       # tick within the period
        self.level = 0                     # what the pin shows (one clock late)


class Pwm:
    """Contract: per channel a period of TOP+1 ticks, high for the first DUTY
    ticks; a tick is 2^PRE clocks counted from the clock a channel first
    turned on with both off; written values take effect at the end of a
    period, or at once while the channel is off. The output follows its
    counter one clock late."""

    def __init__(self):
        self.on = [False, False]
        self.pre = 0
        self.pin = [0, 0]
        self.route = [False, False]
        self.clocks_on = 0                 # clocks since a channel turned on from all off
        self.ch = [Channel(), Channel()]

    def edge(self, ctrl=None, chw=(None, None)):
        tick = self.clocks_on % (1 << self.pre) == (1 << self.pre) - 1   # a tick ends
        for i, c in enumerate(self.ch):
            if not self.on[i]:
                c.cur_top, c.cur_duty, c.pos, c.level = c.top, c.duty, 0, 0
                continue
            c.level = int(c.pos < c.cur_duty)
            if tick:
                if c.pos == c.cur_top:
                    c.pos, c.cur_top, c.cur_duty = 0, c.top, c.duty
                else:
                    c.pos += 1
        for i, v in enumerate(chw):
            if v is not None:
                self.ch[i].top, self.ch[i].duty = v & 0xFFFF, v >> 16
        self.clocks_on = (self.clocks_on + 1) % 128 if any(self.on) else 0
        if ctrl is not None:
            self.on = [bool(ctrl & 1), bool(ctrl & 2)]
            self.pre = (ctrl >> 4) & 7
            self.pin = [(ctrl >> 8) & 7, (ctrl >> 12) & 7]
            self.route = [bool(ctrl & 0x800), bool(ctrl & 0x8000)]

    def pins(self):
        """{pin: level} for every routed pin; channel 0 wins a shared pin."""
        out = {}
        for i in (1, 0):
            if self.route[i]:
                out[self.pin[i]] = self.ch[i].level
        return out


class Chip:
    """The registers that decide the pins, and the watchdog's reset of them."""

    def __init__(self):
        self.wdog = Watchdog()
        self.reset_regs()
        self.after_reset = True

    def reset_regs(self):
        self.gpio_out, self.gpio_sel = 0x00, 0xFF
        self.pwm = Pwm()

    def edge(self, store=None):
        """store: (offset, data) or None. Returns True if this edge is a reset edge."""
        off, data = store if store else (None, 0)
        held = self.wdog.edge(ctrl=data if off == 0x24 else None, kick=data if off == 0x28 else None)
        if held:
            self.reset_regs()
            self.after_reset = True
            return True
        self.after_reset = False
        self.pwm.edge(ctrl=data if off == 0x2C else None,
                      chw=(data if off == 0x30 else None, data if off == 0x34 else None))
        d8 = data & 0xFF
        if off == 0x00:   self.gpio_out = d8
        elif off == 0x08: self.gpio_sel = d8
        elif off == 0x18: self.gpio_out |= d8
        elif off == 0x1C: self.gpio_out &= ~d8 & 0xFF
        elif off == 0x20: self.gpio_out ^= d8
        return False

    def predict(self):
        """(mask, value): the pins this model can name, and their values."""
        if self.after_reset:
            return 0xFF, UO_RESET
        mask = (~self.gpio_sel) & 0xFF
        val = self.gpio_out & mask
        for p, lvl in self.pwm.pins().items():
            if self.gpio_sel >> p & 1:
                mask |= 1 << p
                val |= lvl << p
        return mask, val


def check_trace(path, want_bites=None, verbose=True):
    stores, pins, bites, end = {}, [], [], None
    with open(path) as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == "W":
                stores[int(t[1])] = (int(t[2], 16), int(t[3], 16))
            elif t[0] == "P":
                pins.append((int(t[1]), int(t[2], 16)))
            elif t[0] == "R":
                bites.append(int(t[1]))
            elif t[0] == "E":
                end = int(t[1])
    problems = []
    if end is None or not pins:
        return ["the trace has no end line or no pin values"], {}
    chip = Chip()
    pi, uo = 0, None
    predicted_bites = []
    held_prev = False
    known = pwm_known = 0
    for e in range(end + 1):
        while pi < len(pins) and pins[pi][0] <= e:
            uo = pins[pi][1]
            pi += 1
        mask, val = chip.predict()
        known += bin(mask).count("1")
        pwm_known += sum(1 for p in chip.pwm.pins() if chip.gpio_sel >> p & 1) if not chip.after_reset else 0
        if uo is None or (uo & mask) != val:
            if len(problems) < 12:
                problems.append("edge %d: uo_out %s, the model says %02x on mask %02x"
                                % (e, "x" if uo is None else "%02x" % uo, val, mask))
            elif len(problems) == 12:
                problems.append("... (more mismatches)")
        held = chip.edge(stores.get(e))
        if held and not held_prev:
            predicted_bites.append(e)
        held_prev = held
    if predicted_bites != bites:
        problems.append("watchdog resets at edges %s, the model says %s" % (bites, predicted_bites))
    if want_bites is not None and len(predicted_bites) != want_bites:
        problems.append("%d watchdog resets, the run needs %d" % (len(predicted_bites), want_bites))
    stats = {"edges": end + 1, "stores": len(stores), "pin_values": known,
             "pwm_pin_clocks": pwm_known, "bites": predicted_bites}
    if verbose:
        print("periph model: %d edges, %d stores, %d pin values compared (%d of them PWM), "
              "watchdog resets at %s" % (end + 1, len(stores), known, pwm_known, predicted_bites))
    return problems, stats


# ---------------------------------------------------------------- self-test
def _waveform(top, duty, pre, n):
    """Channel 0 alone, enabled from all-off: its pin level for n clocks."""
    p = Pwm()
    p.edge(chw=((duty << 16) | top, None))
    p.edge()
    p.edge(ctrl=0x801 | (pre << 4))
    out = []
    for _ in range(n):
        out.append(p.pins()[0])
        p.edge()
    return out


def selftest():
    errs = []

    def ok(c, m):
        if not c:
            errs.append(m)

    w = _waveform(top=4, duty=2, pre=0, n=21)
    # first clock after enabling: the registered output is still low
    ok(w == [0] + [1, 1, 0, 0, 0] * 4, "top 4 duty 2: %s" % w)
    ok(_waveform(3, 0, 0, 12)[1:] == [0] * 11, "duty 0 is always low")
    ok(_waveform(3, 9, 0, 12)[1:] == [1] * 11, "duty > top is always high")
    w = _waveform(top=1, duty=1, pre=2, n=17)
    ok(w[1:] == [1, 1, 1, 1, 0, 0, 0, 0] * 2, "prescale 4: %s" % w)
    # glitch-free update: a write mid-period waits for the period to end
    p = Pwm()
    p.edge(chw=((3 << 16) | 9, None)); p.edge(); p.edge(ctrl=0x801)
    lv = []
    for k in range(30):
        lv.append(p.pins()[0])
        p.edge(chw=(((8 << 16) | 4) if k == 5 else None, None))
    ok(lv[1:11] == [1, 1, 1, 0, 0, 0, 0, 0, 0, 0] and lv[11:16] == [1] * 5, "period after a mid-period write: %s" % lv)
    # watchdog: TO 0 bites 2^11 + 1 edges after the start, for BITE edges
    wd = Watchdog()
    wd.edge(ctrl=0x01)
    n = 0
    while not wd.biting:
        wd.edge(); n += 1
    ok(n == (1 << 11) + 1, "TO 0 expires after %d edges" % n)
    held = sum(wd.edge() for _ in range(20))
    ok(held == BITE and wd.fired and not wd.running and wd.to == 15, "bite length %d" % held)
    wd = Watchdog(); wd.edge(ctrl=0x11); wd.edge(ctrl=0x00)
    ok(wd.running and wd.to == 1, "EN and TO are locked once running")
    for _ in range(3000):
        wd.edge()
    wd.edge(kick=KEY)
    ok(not wd.biting, "a kick in time keeps it quiet")
    wd.edge(kick=0x5A)
    ok(wd.biting == BITE, "a wrong key bites at once")
    wd = Watchdog(); wd.edge(kick=0x00)
    ok(not wd.biting, "kicks are ignored while it is off")
    for e in errs:
        print("  FAIL  periph model self-test: " + e)
    print("periph model self-test: %d failures" % len(errs))
    return not errs


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.exit(0 if selftest() else 1)
    want = int(sys.argv[2]) if len(sys.argv) > 2 else None
    probs, _ = check_trace(sys.argv[1], want_bites=want)
    for p in probs:
        print("  FAIL  " + p)
    print("PERIPH MODEL CHECK %s" % ("PASSED" if not probs else "FAILED"))
    sys.exit(0 if not probs else 1)
