#!/usr/bin/env python3
"""period_wave.py — draw docs/images/period_wave.svg, periodic deadlines
(docs/ROADMAP.md rank 4, the TPER instruction) on a timebase ruler, from a
real simulation trace.

    python3 docs/tools/period_wave.py            write the SVG
    python3 docs/tools/period_wave.py --check    exit 1 if the SVG is stale
    python3 docs/tools/period_wave.py --mutants  show the check catches broken copies

The trace, docs/images/period_trace.txt, is what `make period-periph` writes
(test/tb_period.sv, +TRACE): one line per rising edge of a trigger output,
with the timebase value on that clock, whether the channel is still armed
and the LATE flag. That target fails if the bench's trace and this file
differ, so the picture cannot drift from the RTL. Every pulse below sits on
the tick the simulation printed.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "period_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "period_wave.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
CH = ["#ff5d73", "#4f8cff"]
LATEC = "#ffd166"
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^ch ([01]) rise (\d+) armed ([01]) late ([01])$")
PW = 4   # the bench's pulse width in ticks (TPW 4)


def parse(text):
    ev = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"period_wave: trace line {n} is not a trace line: {line!r}")
        ch, t, a, l = (int(x) for x in m.groups())
        ev.append(dict(ch=ch, t=t, armed=a == 1, late=l == 1))
    if len(ev) < 6:
        raise SystemExit(f"period_wave: the trace has {len(ev)} edges, too few to draw")
    return ev


def draw(ev):
    t_lo = (min(e["t"] for e in ev) // 50) * 50 - 20
    t_hi = max(e["t"] for e in ev) + 30
    x0, x1 = 150, 1130
    w, h = 1200, 480
    X = lambda t: x0 + (t - t_lo) * (x1 - x0) / (t_hi - t_lo)
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>Periodic deadlines: one TARM, then no software per pulse</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>TPER gives a trigger channel a period; each firing re-arms it one period after the deadline that fired · general builds only</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>every pulse sits on the timebase tick the RTL simulation printed: make period-periph (test/tb_period.sv)</text>",
         f"<rect x='24' y='112' width='{w-48}' height='{h-140}' rx='14' fill='{CARD}' stroke='{EDGE}'/>"]
    lanes = {0: 190, 1: 300}
    # LATE is one sticky flag for the unit: the firing that set it is the
    # first edge whose line shows it
    first_late = next((e for e in ev if e["late"]), None)
    # ruler
    ry = 380
    b.append(f"<line x1='{x0}' y1='{ry}' x2='{x1}' y2='{ry}' stroke='{EDGE}' stroke-width='1.5'/>")
    for t in range((t_lo // 50 + 1) * 50, t_hi, 50):
        b.append(f"<line x1='{X(t):.1f}' y1='{ry-4}' x2='{X(t):.1f}' y2='{ry+4}' stroke='{DIM}'/>")
        b.append(f"<text x='{X(t):.1f}' y='{ry+20}' fill='{DIM}' font-size='11' text-anchor='middle'>{t}</text>")
    b.append(f"<text x='{x0-14}' y='{ry+4}' fill='{DIM}' font-size='12' text-anchor='end'>timebase</text>")
    for ch, y in lanes.items():
        col = CH[ch]
        b.append(f"<text x='{x0-14}' y='{y+4}' fill='{col}' font-size='14' font-weight='600' text-anchor='end'>trigger {ch}</text>")
        b.append(f"<line x1='{x0}' y1='{y+20}' x2='{x1}' y2='{y+20}' stroke='{EDGE}' stroke-width='1.2'/>")
        mine = [e for e in ev if e["ch"] == ch]
        prev = None
        for e in mine:
            xa, xb = X(e["t"]), X(e["t"] + PW)
            c = LATEC if e is first_late else col
            b.append(f"<rect x='{xa:.1f}' y='{y-20}' width='{max(xb-xa, 3):.1f}' height='40' rx='2' fill='{c}'/>")
            b.append(f"<text x='{xa:.1f}' y='{y-28}' fill='{FG}' font-size='11' text-anchor='middle'>{e['t']}</text>")
            if prev is not None and prev["armed"] and prev is not first_late:
                d = e["t"] - prev["t"]
                xm = (X(prev["t"]) + xa) / 2
                b.append(f"<path d='M{X(prev['t']):.1f},{y+30} Q{xm:.1f},{y+52} {xa:.1f},{y+30}' fill='none' stroke='{DIM}' stroke-width='1.2'/>")
                b.append(f"<text x='{xm:.1f}' y='{y+60}' fill='{DIM}' font-size='11' text-anchor='middle'>+{d}</text>")
            if not e["armed"]:
                b.append(f"<text x='{xb+6:.1f}' y='{y-6}' fill='{FG}' font-size='11'>TPER 0 before it:</text>")
                b.append(f"<text x='{xb+6:.1f}' y='{y+8}' fill='{FG}' font-size='11'>last firing, disarms</text>")
            prev = e
    # the late start on channel 0
    late = [e for e in ev if e["ch"] == 0 and e["late"]]
    if len(late) >= 3:
        d0 = late[1]["t"] - (late[2]["t"] - late[1]["t"])
        xd = X(d0)
        b.append(f"<line x1='{xd:.1f}' y1='{lanes[0]-44}' x2='{xd:.1f}' y2='{ry}' stroke='{LATEC}' stroke-width='1.2' stroke-dasharray='4 3'/>")
        b.append(f"<text x='{xd-6:.1f}' y='{lanes[0]-48}' fill='{LATEC}' font-size='11' text-anchor='end'>armed for {d0}, already past: fires late (LATE set), then {d0}+{late[2]['t']-late[1]['t']} and onward</text>")
    b.append(f"<text x='{w/2}' y='{h-14}' fill='{DIM}' font-size='12' text-anchor='middle'>pulses are 4 ticks wide (TPW 4) · arcs show the spacing between firings of one channel</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>Periodic deadlines (measured, make period-periph)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    lines = text.splitlines()
    cases = [
        ("the picture is edited by hand", text, svg.replace(">+50<", ">+51<", 1)),
        ("the trace shows a firing a tick late", text.replace("rise 160 ", "rise 161 ", 1), svg),
        ("the trace says the channel disarmed early", text.replace("rise 310 armed 1", "rise 310 armed 0", 1), svg),
        ("a trace line is garbled", text.replace("late 0", "late", 1), svg),
        ("the trace is cut short", "\n".join(lines[:3]), svg),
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
    print(f"period_wave mutants: {len(cases) - bad}/{len(cases)} caught")
    return 1 if bad else 0


def main(argv):
    text = open(TRACE).read()
    svg = draw(parse(text))
    if "--mutants" in argv:
        return mutants(text, svg)
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT).read() != svg:
            print(f"period_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/period_wave.py")
            return 1
        print("period_wave: picture up to date with the trace")
        return 0
    open(OUT, "w").write(svg)
    print(f"period_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
