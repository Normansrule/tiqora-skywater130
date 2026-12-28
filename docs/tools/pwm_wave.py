#!/usr/bin/env python3
"""pwm_wave.py — draw docs/images/pwm_wave.svg, the two PWM channels
(src/periph/tp_pwm.sv, the general builds) at the pins, from a real
simulation.

    python3 docs/tools/pwm_wave.py --extract test/periph_trace.txt OUT
                                             cut the directed PWM cases out
                                             of make periph's pin trace
    python3 docs/tools/pwm_wave.py            write the SVG
    python3 docs/tools/pwm_wave.py --check    exit 1 if the SVG is stale
    python3 docs/tools/pwm_wave.py --mutants  show the check catches broken copies

`make periph` runs sw/examples/periph_e2e.c, whose directed PWM cases put
channel 0 on uo_out[0] and channel 1 on uo_out[1], then change channel 0's
duty and its period in mid-period, then set "always low" and "always high".
--extract keeps a window of clocks around each of those register stores:
the stores to PWM_CTRL, PWM0 and PWM1, and every change of uo_out[1:0], in
clocks after the store the window is anchored on. `make periph` compares
that with docs/images/pwm_trace.txt. Every "high / period" label below is
measured here from the drawn pins, not taken from the program.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "pwm_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "pwm_wave.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
CH = ["#ff5d73", "#4f8cff"]
WR = "#ffd166"
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
REG = {"2c": "PWM_CTRL", "30": "PWM0", "34": "PWM1"}
# (anchor store, clocks before, clocks after, title)
PANELS = [
    (("2c", 0x00009803), 4, 56, "both channels on: channel 0 TOP 9 DUTY 3, channel 1 TOP 4 DUTY 4"),
    (("30", 0x00070009), 16, 44, "channel 0 DUTY 3 -> 7 in mid-period"),
    (("30", 0x00010002), 16, 44, "channel 0 TOP 9 -> 2, DUTY 1 in mid-period"),
    (("30", 0x00000007), 16, 104, "DUTY 0: always low (channel 0); DUTY 100 > TOP: always high (channel 1)"),
]
WLINE = re.compile(r"^panel ([0-3]) w (-?\d+) (PWM_CTRL|PWM0|PWM1) ([0-9a-f]{8})$")
PLINE = re.compile(r"^panel ([0-3]) t (-?\d+) pin0 ([01]) pin1 ([01])$")


def extract(path):
    rows = []
    for raw in open(path):
        f = raw.split()
        if f and f[0] in "PW":
            rows.append(f)
    out = []
    for k, ((reg, val), before, after, _) in enumerate(PANELS):
        t0 = next((int(f[1]) for f in rows if f[0] == "W" and f[2] == reg and int(f[3], 16) == val), None)
        if t0 is None:
            raise SystemExit(f"pwm_wave: no store of {val:08x} to {REG[reg]} in {path}")
        pins = None
        last = None
        for f in rows:
            t = int(f[1])
            if f[0] == "P":
                if t < t0 - before:
                    pins = int(f[2], 16) & 3
                    continue
                if t > t0 + after:
                    break
                p = int(f[2], 16) & 3
                if last is None:
                    out.append(f"panel {k} t {-before} pin0 {(pins or 0) & 1} pin1 {(pins or 0) >> 1}")
                    last = pins or 0
                if p != last:
                    line = f"panel {k} t {t - t0} pin0 {p & 1} pin1 {p >> 1}"
                    if out[-1].startswith(f"panel {k} t {t - t0} "):
                        out[-1] = line
                    else:
                        out.append(line)
                    last = p
            elif f[2] in REG and t0 - before <= t <= t0 + after:
                if last is None:
                    out.append(f"panel {k} t {-before} pin0 {(pins or 0) & 1} pin1 {(pins or 0) >> 1}")
                    last = pins or 0
                out.append(f"panel {k} w {t - t0} {REG[f[2]]} {f[3]}")
    return "\n".join(out) + "\n"


def parse(text):
    pan = {}
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        m = WLINE.match(s)
        if m:
            k, t, reg, v = int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4), 16)
            pan.setdefault(k, dict(p=[], w=[]))["w"].append((t, reg, v))
            continue
        m = PLINE.match(s)
        if not m:
            raise SystemExit(f"pwm_wave: trace line {n} is not a trace line: {line!r}")
        k, t, a, b = (int(x) for x in m.groups())
        p = pan.setdefault(k, dict(p=[], w=[]))["p"]
        if p and t <= p[-1][0]:
            raise SystemExit(f"pwm_wave: trace line {n}: time does not move forward")
        p.append((t, a, b))
    if sorted(pan) != list(range(len(PANELS))) or any(not v["p"] or not v["w"] for v in pan.values()):
        raise SystemExit("pwm_wave: the trace must hold every panel, with pins and its store")
    return pan


def pulses(p, ch, t_end):
    """(rise, high, period) for each whole period seen on one pin."""
    rises, falls = [], []
    for (t, *v), (_, *u) in zip(p[1:], p):
        if v[ch] != u[ch]:
            (rises if v[ch] else falls).append(t)
    out = []
    for a, b in zip(rises, rises[1:]):
        f = next((x for x in falls if a < x <= b), None)
        if f is not None:
            out.append((a, f - a, b - a))
    return out


def draw(pan):
    w = 1200
    ph = 182
    h = 130 + ph * len(PANELS)
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>Two PWM channels at the pins: glitch-free updates</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>make periph (test/tb_periph.sv), PRE 0: one tick per clock · a store waits in a shadow register until the period ends · general builds only</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>labels are high / period in clocks, measured from the drawn pins</text>"]
    x0, x1 = 190, 1150
    for k, (_, before, after, title) in enumerate(PANELS):
        p, ws = pan[k]["p"], pan[k]["w"]
        t_lo, t_hi = -before, after
        X = lambda t: x0 + (min(max(t, t_lo), t_hi) - t_lo) * (x1 - x0) / (t_hi - t_lo)
        top = 108 + ph * k
        b.append(f"<rect x='24' y='{top}' width='{w-48}' height='{ph-14}' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
        b.append(f"<text x='44' y='{top+26}' fill='{FG}' font-size='14' font-weight='700'>{title}</text>")
        for t, reg, v in ws:
            xw = X(t)
            b.append(f"<line x1='{xw:.1f}' y1='{top+34}' x2='{xw:.1f}' y2='{top+ph-22}' stroke='{WR}' stroke-width='1.2' stroke-dasharray='4 3'/>")
            txt = f"{reg} = {v & 0xFFFF:d} top, {v >> 16:d} duty" if reg != "PWM_CTRL" else f"PWM_CTRL = 0x{v:04X}"
            b.append(f"<text x='{xw+4:.1f}' y='{top+46}' fill='{WR}' font-size='11'>{txt}</text>")
        for ch in (0, 1):
            yb = top + 82 + ch * 46
            col = CH[ch]
            b.append(f"<text x='{x0-12}' y='{yb+4}' fill='{col}' font-size='12' font-weight='600' text-anchor='end'>uo_out[{ch}] PWM{ch}</text>")
            pts, lvl = [], None
            for t, *v in p:
                y = yb - 12 if v[ch] else yb + 12
                if lvl is None:
                    pts.append(f"{X(t_lo):.1f},{y}")
                elif v[ch] != lvl:
                    pts += [f"{X(t):.1f},{yb - 12 if lvl else yb + 12}", f"{X(t):.1f},{y}"]
                lvl = v[ch]
            pts.append(f"{X(t_hi):.1f},{yb - 12 if lvl else yb + 12}")
            b.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{col}' stroke-width='2'/>")
            if lvl is not None and not any(v[ch] != p[0][1 + ch] for _, *v in p):
                b.append(f"<text x='{x1:.1f}' y='{yb-16}' fill='{col}' font-size='11' text-anchor='end'>always {'high' if lvl else 'low'} in this window</text>")
            prev = None
            for a, hi, per in pulses(p, ch, t_hi):
                lab = f"{hi}/{per}"
                if lab != prev:
                    b.append(f"<text x='{X(a):.1f}' y='{yb-16}' fill='{col}' font-size='11'>{lab}</text>")
                prev = lab
        # ruler
        ry = top + ph - 22
        for t in range(((t_lo + 9) // 10) * 10, t_hi + 1, 10):
            b.append(f"<text x='{X(t):.1f}' y='{ry+6}' fill='{DIM}' font-size='10' text-anchor='middle'>{t:+d}</text>")
    b.append(f"<text x='{w/2}' y='{h-14}' fill='{DIM}' font-size='12' text-anchor='middle'>clocks are counted from the dashed store at 0 · a period is TOP+1 ticks, high for the first DUTY of them</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>PWM channels (measured, make periph)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    lines = text.splitlines()
    i = next(n for n, l in enumerate(lines) if l.startswith("panel 1 t ") and int(l.split()[3]) > 10 and " pin0 0 " in l)
    late = lines[:i] + [re.sub(r" t (-?\d+) ", lambda m: f" t {int(m.group(1)) + 1} ", lines[i])] + lines[i + 1:]
    cases = [
        ("the picture is edited by hand", text, svg.replace(">3/10<", ">4/10<", 1)),
        ("a falling edge of channel 0 a clock late after the update", "\n".join(late), svg),
        ("the store lands on another register", text.replace(" PWM0 00070009", " PWM1 00070009"), svg),
        ("a panel is missing", "\n".join(l for l in lines if not l.startswith("panel 3 ")), svg),
        ("a trace line is garbled", text.replace(" pin1 ", " pin2 ", 1), svg),
    ]
    bad = 0
    for name, t, pic in cases:
        try:
            caught = draw(parse(t)) != pic
            why = "picture and trace differ" if caught else ""
        except SystemExit as e:
            caught, why = True, str(e)
        print(f"  {'caught' if caught else 'MISSED'}  {name}  ({why[:70]})")
        bad += not caught
    print(f"pwm_wave mutants: {len(cases) - bad}/{len(cases)} caught")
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
            print(f"pwm_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/pwm_wave.py")
            return 1
        print("pwm_wave: picture up to date with the trace")
        return 0
    open(OUT, "w").write(svg)
    print(f"pwm_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
