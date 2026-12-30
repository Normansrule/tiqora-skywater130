#!/usr/bin/env python3
"""latency_wave.py — draw docs/images/latency_wave.svg: how long after a
TWAIT deadline software resumes, for a deadline on each phase of the
nibble-serial core's 8-clock register rotation, from a real simulation.

    python3 docs/tools/latency_wave.py --extract test/latency_out.txt OUT
                                             keep the per-deadline lines
    python3 docs/tools/latency_wave.py           write the SVG
    python3 docs/tools/latency_wave.py --check   exit 1 if the SVG is stale
    python3 docs/tools/latency_wave.py --mutants show the check catches broken copies

`make latency` runs sw/examples/wake_latency.c on the RTL: 16 deadlines,
20,000 clocks apart plus an offset of 0 to 7 (every rotation phase,
twice), each waited for with TWAIT and followed by a read of the timebase.
It prints each deadline's latency (the timebase read minus the deadline);
`make latency` compares those lines with docs/images/latency_trace.txt.
The picture is drawn from them alone.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "latency_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "latency_wave.svg")
ROT = 8                         # clocks in one register rotation

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
DL, RES, BAR, PH = "#ff5d73", "#3ddc97", "#4f8cff", "#ffd166"
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^deadline (\d+) offset (\d) late (\d+)$")


def extract(path):
    keep = [l.strip() for l in open(path) if LINE.match(l.strip())]
    return "\n".join(keep) + "\n"


def parse(text):
    rows = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"latency_wave: trace line {n} is not a trace line: {line!r}")
        rows.append(tuple(int(g) for g in m.groups()))
    if [r[0] for r in rows] != list(range(16)) or any(r[1] != r[0] % ROT for r in rows):
        raise SystemExit("latency_wave: the trace must hold deadlines 0-15 with offsets 0-7 twice")
    return rows


def draw(text):
    rows = parse(text)
    by = {}
    for i, off, late in rows:
        by.setdefault(off, []).append(late)
    lo, hi = min(r[2] for r in rows), max(r[2] for r in rows)
    land = sorted({(off + late) % ROT for _, off, late in rows})
    w, h = 1200, 666
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>Waking from TWAIT: {lo} to {hi} clocks, set by the register rotation</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>make latency (sw/examples/wake_latency.c on the RTL) · 16 deadlines, two on each of the 8 phases · latency = the timebase read after TWAIT minus the deadline</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>the trigger pin is exact on the deadline tick; only the software's resumption waits for the core</text>"]
    # panel 1: latency per phase
    b.append(f"<rect x='24' y='108' width='{w-48}' height='300' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
    b.append(f"<text x='44' y='134' fill='{FG}' font-size='14' font-weight='700'>latency by the deadline's phase (both runs of each phase drawn; they agree)</text>")
    x0, x1, yb, yt = 120, 1140, 370, 160
    Y = lambda v: yb - v * (yb - yt) / (hi + 3)
    for v in range(0, hi + 3, 2):
        b.append(f"<line x1='{x0}' y1='{Y(v):.1f}' x2='{x1}' y2='{Y(v):.1f}' stroke='{EDGE}' stroke-width='0.6'/>")
        b.append(f"<text x='{x0-8}' y='{Y(v)+4:.1f}' fill='{DIM}' font-size='10' text-anchor='end'>{v}</text>")
    b.append(f"<text x='{x0-40}' y='{(yb+yt)/2}' fill='{DIM}' font-size='11' text-anchor='middle' transform='rotate(-90 {x0-40} {(yb+yt)/2})'>clocks</text>")
    cw = (x1 - x0) / ROT
    for off in range(ROT):
        vals = by.get(off, [])
        cx = x0 + cw * (off + 0.5)
        for k, v in enumerate(vals):
            bx = cx - 34 + 36 * k
            b.append(f"<rect x='{bx:.1f}' y='{Y(v):.1f}' width='32' height='{yb - Y(v):.1f}' fill='{BAR}' opacity='{0.95 - 0.3*k:.2f}'/>")
            b.append(f"<text x='{bx+16:.1f}' y='{Y(v)-6:.1f}' fill='{FG}' font-size='12' text-anchor='middle'>{v}</text>")
        b.append(f"<text x='{cx:.1f}' y='{yb+18}' fill='{PH}' font-size='12' text-anchor='middle'>offset {off}</text>")
    b.append(f"<text x='{(x0+x1)/2}' y='{yb+34}' fill='{DIM}' font-size='11' text-anchor='middle'>the deadline's offset within the 8-clock rotation (deadline = start + 20,000·(i+1) + offset)</text>")
    # panel 2: the mechanism, one rotation strip per phase
    b.append(f"<rect x='24' y='422' width='{w-48}' height='{h-446}' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
    lm = land[0] if len(land) == 1 else None
    title = (f"offset + latency ≡ {lm} (mod 8) for all 16: the core resumes on the same rotation phase whatever the deadline's phase"
             if lm is not None else "offset + latency does not land on one phase")
    b.append(f"<text x='44' y='448' fill='{FG if lm is not None else DL}' font-size='14' font-weight='700'>{title}</text>")
    sx0, cell = 150, 30
    for j, off in enumerate([0, 3, 6, 7]):
        late = by[off][0]
        y = 476 + 34 * j
        b.append(f"<text x='{sx0-12}' y='{y+15}' fill='{PH}' font-size='12' text-anchor='end'>offset {off}</text>")
        for c in range(off - 1, off + late + 2):
            if c < 0 or c > 32:
                continue
            x = sx0 + c * cell
            ph = c % ROT
            b.append(f"<rect x='{x}' y='{y}' width='{cell-2}' height='22' fill='{'#232a35' if ph else '#2e3a4d'}' stroke='{EDGE}' stroke-width='0.5'/>")
            b.append(f"<text x='{x+cell/2-1}' y='{y+15}' fill='{DIM}' font-size='10' text-anchor='middle'>{ph}</text>")
        b.append(f"<rect x='{sx0 + off*cell}' y='{y}' width='{cell-2}' height='22' fill='none' stroke='{DL}' stroke-width='2'/>")
        r = off + late
        b.append(f"<rect x='{sx0 + r*cell}' y='{y}' width='{cell-2}' height='22' fill='none' stroke='{RES}' stroke-width='2'/>")
        b.append(f"<line x1='{sx0 + off*cell + cell - 2}' y1='{y+25}' x2='{sx0 + r*cell}' y2='{y+25}' stroke='{RES}' stroke-width='1' stroke-dasharray='3 3'/>")
        b.append(f"<text x='{sx0 + r*cell + cell + 4}' y='{y+15}' fill='{RES}' font-size='12'>+{late}</text>")
    b.append(f"<text x='{w-44}' y='{h-40}' fill='{DIM}' font-size='11' text-anchor='end'><tspan fill='{DL}'>red</tspan>: the deadline · <tspan fill='{RES}'>green</tspan>: the timebase value software reads · cells: clocks, numbered (start + 20,000·(i+1) + n) mod 8</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>TWAIT wake latency (measured, make latency)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    cases = [
        ("the picture is edited by hand", text, svg.replace("whatever the deadline", "whichever the deadline", 1)),
        ("one deadline resumes a clock later", text.replace("deadline 3 offset 3 late 13", "deadline 3 offset 3 late 14"), svg),
        ("the second run differs from the first", text.replace("deadline 12 offset 4 late 12", "deadline 12 offset 4 late 11"), svg),
        ("a deadline is missing", "\n".join(l for l in text.splitlines() if not l.startswith("deadline 9 ")), svg),
        ("an offset is wrong", text.replace("deadline 5 offset 5", "deadline 5 offset 4"), svg),
        ("a trace line is garbled", text.replace("late 16", "late x", 1), svg),
    ]
    bad = 0
    for name, t2, pic in cases:
        try:
            caught = draw(t2) != pic
            why = "picture and trace differ" if caught else ""
        except SystemExit as e:
            caught, why = True, str(e)
        print(f"  {'caught' if caught else 'MISSED'}  {name}  ({why[:70]})")
        bad += not caught
    print(f"latency_wave mutants: {len(cases) - bad}/{len(cases)} caught")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["--extract"]:
        open(argv[2], "w").write(extract(argv[1]))
        return 0
    text = open(TRACE).read()
    svg = draw(text)
    if "--mutants" in argv:
        return mutants(text, svg)
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT).read() != svg:
            print(f"latency_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/latency_wave.py")
            return 1
        print("latency_wave: picture up to date with the trace")
        return 0
    open(OUT, "w").write(svg)
    print(f"latency_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
