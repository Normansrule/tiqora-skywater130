#!/usr/bin/env python3
"""wdog_wave.py — draw docs/images/wdog_wave.svg, the watchdog
(src/periph/tp_wdog.sv, the general builds) biting, from a real simulation.

    python3 docs/tools/wdog_wave.py --extract test/periph_trace.txt OUT
                                             cut the watchdog part out of
                                             make periph's trace
    python3 docs/tools/wdog_wave.py            write the SVG
    python3 docs/tools/wdog_wave.py --check    exit 1 if the SVG is stale
    python3 docs/tools/wdog_wave.py --mutants  show the check catches broken copies

`make periph` runs sw/examples/periph_e2e.c, which starts the watchdog
with TO 2 (2^13 = 8,192 clocks), tries to stop it, kicks it eight times at
growing gaps, then stops kicking; after the reset it starts it again and
writes a wrong key. --extract keeps, in clocks after the first store to
WDOG_CTRL: every store to WDOG_CTRL and WDOG_KICK, every rising edge of
the chip's internal reset, and uo_out for a few clocks either side of each
reset. `make periph` compares that with docs/images/wdog_trace.txt. The
gaps and the "kick to reset" times in the picture are measured here from
the trace.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "wdog_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "wdog_wave.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
KICK, BITE, SAW, PIN = "#3ddc97", "#ff5d73", "#4f8cff", "#ffd166"
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^t (\d+) (w (WDOG_CTRL|WDOG_KICK) ([0-9a-f]{8})|reset|uo_out ([0-9a-f]{2}))$")
REG = {"24": "WDOG_CTRL", "28": "WDOG_KICK"}
NEAR = 12        # clocks of uo_out kept either side of a reset


def extract(path):
    rows = [raw.split() for raw in open(path) if raw.strip()]
    t0 = next(int(f[1]) for f in rows if f[0] == "W" and f[2] == "24")
    resets = [int(f[1]) for f in rows if f[0] == "R" and int(f[1]) >= t0]
    out, level, opened = [], None, set()
    for f in rows:
        t = int(f[1])
        if f[0] == "P":
            for r in resets:
                # the level the pins hold as the window opens
                if r not in opened and t >= r - NEAR and level is not None:
                    out.append((r - NEAR - 0.5, f"t {r - NEAR - t0} uo_out {level:02x}"))
                    opened.add(r)
            if any(r - NEAR <= t <= r + NEAR for r in resets):
                out.append((t, f"t {t - t0} uo_out {int(f[2], 16):02x}"))
            level = int(f[2], 16)
            continue
        if t < t0:
            continue
        if f[0] == "W" and f[2] in REG:
            out.append((t, f"t {t - t0} w {REG[f[2]]} {int(f[3], 16):08x}"))
        elif f[0] == "R":
            out.append((t, f"t {t - t0} reset"))
    for r in resets:
        if r not in opened and level is not None:
            out.append((r - NEAR - 0.5, f"t {r - NEAR - t0} uo_out {level:02x}"))
    out.sort(key=lambda x: x[0])
    return "\n".join(l for _, l in out) + "\n"


def parse(text):
    ev = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"wdog_wave: trace line {n} is not a trace line: {line!r}")
        t = int(m.group(1))
        if ev and t < ev[-1][0]:
            raise SystemExit(f"wdog_wave: trace line {n}: time goes backwards")
        if m.group(3):
            ev.append((t, m.group(3), int(m.group(4), 16)))
        elif m.group(5):
            ev.append((t, "pin", int(m.group(5), 16)))
        else:
            ev.append((t, "reset", None))
    resets = [e[0] for e in ev if e[1] == "reset"]
    if len(resets) != 2:
        raise SystemExit(f"wdog_wave: the trace has {len(resets)} resets, not 2")
    if ev[0][1] != "WDOG_CTRL" or not ev[0][2] & 1:
        raise SystemExit("wdog_wave: the trace must start with the store that enables the watchdog")
    return ev


def timeline(ev):
    """Kicks, the bite and the wrong key, measured from the trace."""
    r1, r2 = [e[0] for e in ev if e[1] == "reset"]
    en = ev[0]
    to = (en[2] >> 4) & 0xF
    period = 1 << (11 + to)
    kicks = [e[0] for e in ev if e[1] == "WDOG_KICK" and e[2] == 0xA5 and e[0] < r1]
    starts = [en[0]] + kicks
    bad = [e for e in ev if e[1] == "WDOG_KICK" and e[2] != 0xA5]
    if not bad:
        raise SystemExit("wdog_wave: no wrong key in the trace")
    lock = [e for e in ev if e[1] == "WDOG_CTRL" and en[0] < e[0] < r1]
    return dict(r1=r1, r2=r2, to=to, period=period, starts=starts, bad=bad[0], lock=lock)


def draw(ev):
    T = timeline(ev)
    w, h = 1200, 580
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>The watchdog: kicked, starved, and fed the wrong key</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>make periph (test/tb_periph.sv) · TO {T['to']}: a reset 2^{11+T['to']} = {T['period']:,} clocks after the last kick · general builds only</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>every time below is a clock count measured from the simulation, after the store that enabled it</text>"]
    # panel 1: the countdown
    b.append(f"<rect x='24' y='108' width='{w-48}' height='250' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
    b.append(f"<text x='44' y='134' fill='{FG}' font-size='14' font-weight='700'>clocks left before a reset (computed from the kicks in the trace)</text>")
    x0, x1, yb, ytop = 90, 1150, 318, 160
    t_hi = T["r1"] + 1200
    X = lambda t: x0 + t * (x1 - x0) / t_hi
    Y = lambda left: yb - left * (yb - ytop) / T["period"]
    b.append(f"<line x1='{x0}' y1='{yb}' x2='{x1}' y2='{yb}' stroke='{EDGE}'/>")
    b.append(f"<line x1='{x0}' y1='{Y(T['period']):.1f}' x2='{x1}' y2='{Y(T['period']):.1f}' stroke='{EDGE}' stroke-dasharray='3 4'/>")
    b.append(f"<text x='{x0-8}' y='{Y(T['period'])+4:.1f}' fill='{DIM}' font-size='10' text-anchor='end'>{T['period']:,}</text>")
    b.append(f"<text x='{x0-8}' y='{yb+4}' fill='{DIM}' font-size='10' text-anchor='end'>0</text>")
    pts = []
    for a, nxt in zip(T["starts"], T["starts"][1:] + [None]):
        end = nxt if nxt is not None else a + T["period"]
        pts += [f"{X(a):.1f},{Y(T['period']):.1f}", f"{X(end):.1f},{Y(T['period'] - (end - a)):.1f}"]
    b.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{SAW}' stroke-width='2'/>")
    for a, c in zip(T["starts"], T["starts"][1:]):
        b.append(f"<line x1='{X(c):.1f}' y1='{yb}' x2='{X(c):.1f}' y2='{Y(T['period'])-6:.1f}' stroke='{KICK}' stroke-width='1.2'/>")
        b.append(f"<text x='{X(c):.1f}' y='{Y(T['period'])-10:.1f}' fill='{KICK}' font-size='10' text-anchor='middle'>+{c - a:,}</text>")
    for e in T["lock"]:
        b.append(f"<text x='{X(e[0])+4:.1f}' y='{yb-6}' fill='{DIM}' font-size='10'>WDOG_CTRL = {e[2]}: ignored (locked)</text>")
    last = T["starts"][-1]
    xb = X(T["r1"])
    b.append(f"<line x1='{xb:.1f}' y1='{ytop-12}' x2='{xb:.1f}' y2='{yb+6}' stroke='{BITE}' stroke-width='2'/>")
    b.append(f"<text x='{x1}' y='134' fill='{BITE}' font-size='13' font-weight='600' text-anchor='end'>red: the reset, {T['r1'] - last:,} clocks after the last kick</text>")
    b.append(f"<text x='{x0}' y='{yb+22}' fill='{KICK}' font-size='11'>green: a kick (0xA5 to WDOG_KICK), with the gap since the one before</text>")
    b.append(f"<text x='{x1}' y='{yb+22}' fill='{DIM}' font-size='11' text-anchor='end'>clocks 0 to {t_hi:,}</text>")
    # panels 2 and 3: the pins at the bite, the wrong key
    def pins_panel(px, title, r, extra):
        pw = (w - 48 - 16) / 2
        b.append(f"<rect x='{px}' y='372' width='{pw:.0f}' height='192' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
        b.append(f"<text x='{px+20}' y='398' fill='{FG}' font-size='14' font-weight='700'>{title}</text>")
        lo, hi = r - NEAR, r + NEAR
        Xp = lambda t: px + 70 + (t - lo) * (pw - 100) / (hi - lo)
        pin = [e for e in ev if e[1] == "pin" and lo <= e[0] <= hi]
        before = [e for e in ev if e[1] == "pin" and e[0] < lo]
        v = before[-1][2] if before else (pin[0][2] if pin else None)
        y = 458
        b.append(f"<text x='{px+58}' y='{y+4}' fill='{PIN}' font-size='12' font-weight='600' text-anchor='end'>uo_out</text>")
        segs, cur, t_a = [], v, lo
        for t, _, val in pin:
            if val != cur:
                segs.append((t_a, t, cur)); t_a, cur = t, val
        segs.append((t_a, hi, cur))
        for a, c, val in segs:
            if val is None:
                continue
            b.append(f"<rect x='{Xp(a):.1f}' y='{y-14}' width='{max(Xp(c)-Xp(a), 1):.1f}' height='28' fill='none' stroke='{PIN}' stroke-width='1.3'/>")
            if Xp(c) - Xp(a) > 22:
                lx = (Xp(a) + Xp(c)) / 2 if not a < r < c else (Xp(a) + Xp(r)) / 2
                b.append(f"<text x='{lx:.1f}' y='{y+4}' fill='{PIN}' font-size='11' text-anchor='middle'>{val:02x}</text>")
        b.append(f"<line x1='{Xp(r):.1f}' y1='{y-36}' x2='{Xp(r):.1f}' y2='{y+26}' stroke='{BITE}' stroke-width='2'/>")
        b.append(f"<text x='{Xp(r)+4:.1f}' y='{y-26}' fill='{BITE}' font-size='11'>internal reset</text>")
        for t, label in extra:
            b.append(f"<line x1='{Xp(t):.1f}' y1='{y-36}' x2='{Xp(t):.1f}' y2='{y+26}' stroke='{KICK}' stroke-dasharray='4 3'/>")
            b.append(f"<text x='{Xp(t)-4:.1f}' y='{y-26}' fill='{KICK}' font-size='11' text-anchor='end'>{label}</text>")
        for t in range(lo, hi + 1, 4):
            b.append(f"<text x='{Xp(t):.1f}' y='{y+46}' fill='{DIM}' font-size='10' text-anchor='middle'>{t - r:+d}</text>")
        after = [e for e in pin if e[0] > r]
        if after:
            b.append(f"<text x='{px+20}' y='{y+72}' fill='{DIM}' font-size='11'>uo_out = {after[0][2]:02x} {after[0][0] - r} clock after the reset edge: GPIO and PWM are off</text>")
        if not after:
            b.append(f"<text x='{px+20}' y='{y+72}' fill='{DIM}' font-size='11'>uo_out holds {v:02x}: the first reset already turned GPIO and PWM off</text>")
        b.append(f"<text x='{px+20}' y='{y+90}' fill='{DIM}' font-size='11'>clocks from the reset edge</text>")
    pins_panel(24, "the bite: GPIO and PWM let go of the pins", T["r1"], [])
    bt, _, bv = T["bad"]
    pins_panel(24 + (w - 48 - 16) / 2 + 16, f"a wrong key (0x{bv:02X}): reset {T['r2'] - bt} clock later", T["r2"], [(bt, f"WDOG_KICK = 0x{bv:02X}")])
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>Watchdog (measured, make periph)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    lines = text.splitlines()
    r = next(l for l in lines if l.endswith(" reset"))
    t = int(r.split()[1])
    cases = [
        ("the picture is edited by hand", text, svg.replace("clocks after the last kick", "clocks after the first kick", 1)),
        ("the bite comes a clock late", text.replace(r, f"t {t + 1} reset"), svg),
        ("a kick is missing", "\n".join(l for l in lines if l != next(x for x in lines if "WDOG_KICK 000000a5" in x)), svg),
        ("the wrong key is the right one", text.replace("WDOG_KICK 0000005a", "WDOG_KICK 000000a5"), svg),
        ("a reset is missing", "\n".join(l for l in lines if l != r), svg),
        ("a trace line is garbled", text.replace(" reset", " rest", 1), svg),
    ]
    bad = 0
    for name, t2, pic in cases:
        try:
            caught = draw(parse(t2)) != pic
            why = "picture and trace differ" if caught else ""
        except SystemExit as e:
            caught, why = True, str(e)
        print(f"  {'caught' if caught else 'MISSED'}  {name}  ({why[:70]})")
        bad += not caught
    print(f"wdog_wave mutants: {len(cases) - bad}/{len(cases)} caught")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["--extract"]:
        open(argv[2], "w").write(extract(argv[1]))
        return 0
    text = open(TRACE).read()
    svg = draw(parse(text))
    if "--mutants" in argv:
        return mutants(text, svg)
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT).read() != svg:
            print(f"wdog_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/wdog_wave.py")
            return 1
        print("wdog_wave: picture up to date with the trace")
        return 0
    open(OUT, "w").write(svg)
    print(f"wdog_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
