#!/usr/bin/env python3
"""filter_wave.py — draw docs/images/filter_wave.svg, the capture glitch
filter (docs/ROADMAP.md rank 1) as waveforms, from real simulation traces.

    python3 docs/tools/filter_wave.py            write the SVG
    python3 docs/tools/filter_wave.py --check    exit 1 if the SVG is stale
    python3 docs/tools/filter_wave.py --mutants  show the check catches broken copies

The traces, docs/images/filter_trace_tile.txt and filter_trace_modes.txt, are
what `make filter-tile` and `make filter-modes` write (test/tb_filter.sv,
+TRACE): one line per clock while a 1-, 2- or 3-clock pulse on ui_in[0]
travels through the capture unit, with the pin, the two-flop synchronizer's
output, the filtered level and the capture event. Those targets fail if a
bench's trace and the committed file differ, so the picture cannot drift
from the RTL. Every edge below is a value the simulation printed.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACES = [("tile", "Tiny Tapeout tile · FILTW = 0", "every pulse is an event"),
          ("modes", "general builds · FILTW = 2", "an edge counts after 3 equal samples")]
OUT = os.path.join(ROOT, "docs", "images", "filter_wave.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
ROWS = [("pin", "ui_in[0]", "#4f8cff"), ("sync", "synchronized", "#adb5bd"),
        ("level", "filtered level", "#3ddc97"), ("event", "capture event", "#ff5d73")]
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^pulse (\d) clock (\d+) pin ([01]) sync ([01]) level ([01]) event ([01])$")
NCLK = 12


def path(name):
    return os.path.join(ROOT, "docs", "images", f"filter_trace_{name}.txt")


def parse(text, name="trace"):
    pulses = {}
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"filter_wave: {name} line {n} is not a trace line: {line!r}")
        p, c, *v = (int(x) for x in m.groups())
        pulses.setdefault(p, []).append(dict(zip([r[0] for r in ROWS], v)))
    for p in (1, 2, 3):
        if len(pulses.get(p, [])) < NCLK:
            raise SystemExit(f"filter_wave: {name} has {len(pulses.get(p, []))} clocks for the {p}-clock pulse, fewer than {NCLK}")
    return pulses


def wave(b, x, y, w, h, vals, col, pulse_style=False):
    step = w / len(vals)
    if pulse_style:     # one-clock event pulses as bars
        b.append(f"<line x1='{x}' y1='{y+h}' x2='{x+w}' y2='{y+h}' stroke='{EDGE}' stroke-width='1.5'/>")
        for i, v in enumerate(vals):
            if v:
                b.append(f"<rect x='{x+i*step+2}' y='{y}' width='{step-4}' height='{h}' rx='3' fill='{col}'/>")
        return
    pts, prev = [], None
    for i, v in enumerate(vals):
        yy = y + (0 if v else h)
        if prev is not None and prev != yy:
            pts.append(f"{x+i*step:.1f},{prev:.1f}")
        pts.append(f"{x+i*step:.1f},{yy:.1f}")
        pts.append(f"{x+(i+1)*step:.1f},{yy:.1f}")
        prev = yy
    b.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{col}' stroke-width='2.5' stroke-linejoin='round'/>")


def draw(traces):
    x0, lab, colw, gap = 40, 150, 250, 26
    head = 26   # panel title row sits above the pulse headers
    w = x0 * 2 + lab + 3 * colw + 2 * gap
    top, ph = 120, 294
    h = top + ph * len(TRACES) + 40
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>Capture glitch filter, clock by clock</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>a 1-, 2- and 3-clock pulse on ui_in[0], capture channel 0 on rising edges</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>every edge below is what the RTL simulation printed: make filter-tile and make filter-modes (test/tb_filter.sv)</text>"]
    for r, (name, title, sub) in enumerate(TRACES):
        pulses = traces[name]
        y = top + r * ph
        b.append(f"<rect x='{x0-20}' y='{y}' width='{w-2*x0+40}' height='{ph-22}' rx='14' fill='{CARD}' stroke='{EDGE}'/>")
        b.append(f"<text x='{x0}' y='{y+30}' fill='{FG}' font-size='16' font-weight='600'>{title}</text>")
        b.append(f"<text x='{x0+len(title)*8.6+14}' y='{y+30}' fill='{DIM}' font-size='13'>{sub}</text>")
        for k, (key, label, col) in enumerate(ROWS):
            ry = y + 74 + head + k * 40
            b.append(f"<text x='{x0}' y='{ry+20}' fill='{col}' font-size='13' font-weight='600'>{label}</text>")
        for p in (1, 2, 3):
            cx = x0 + lab + (p - 1) * (colw + gap)
            clocks = pulses[p][:NCLK]
            n_ev = sum(c["event"] for c in clocks)
            b.append(f"<text x='{cx+colw/2}' y='{y+30+head}' fill='{FG}' font-size='14' font-weight='600' text-anchor='middle'>{p}-clock pulse</text>")
            verdict = "event" if n_ev else "ignored"
            b.append(f"<text x='{cx+colw/2}' y='{y+50+head}' fill='{'#ff5d73' if n_ev else DIM}' font-size='13' text-anchor='middle'>{verdict}</text>")
            for i in range(NCLK + 1):   # clock grid
                gx = cx + i * colw / NCLK
                b.append(f"<line x1='{gx:.1f}' y1='{y+68+head}' x2='{gx:.1f}' y2='{y+228+head}' stroke='{EDGE}' stroke-width='0.6' stroke-dasharray='2 3'/>")
            for k, (key, label, col) in enumerate(ROWS):
                ry = y + 74 + head + k * 40
                wave(b, cx, ry + 4, colw, 22, [c[key] for c in clocks], col, pulse_style=(key == "event"))
    b.append(f"<text x='{w/2}' y='{h-16}' fill='{DIM}' font-size='12' text-anchor='middle'>one column per clock · the filter adds 2 clocks of latency, the same for every edge, so timestamps keep zero jitter</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>Capture glitch filter, clock by clock (measured, make filter)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(texts, svg):
    t, m = texts["tile"], texts["modes"]
    cases = [
        ("the picture is edited by hand", texts, svg.replace(">ignored<", ">event<", 1)),
        ("the general build's trace shows an event for a 1-clock pulse",
         dict(texts, modes=m.replace("pulse 1 clock 6 pin 0 sync 0 level 0 event 0", "pulse 1 clock 6 pin 0 sync 0 level 1 event 1", 1)), svg),
        ("the tile's trace loses an edge", dict(texts, tile=t.replace("sync 1", "sync 0", 1)), svg),
        ("a trace line is garbled", dict(texts, modes=m.replace("event 0", "event", 1)), svg),
        ("a trace stops before the 3-clock pulse", dict(texts, tile="\n".join(t.splitlines()[:20])), svg),
    ]
    bad = 0
    for name, tx, pic in cases:
        try:
            caught = draw({k: parse(v, k) for k, v in tx.items()}) != pic
            why = "picture and traces differ" if caught else ""
        except SystemExit as e:
            caught, why = True, str(e)
        print(f"  {'caught' if caught else 'MISSED'}  {name}  ({why[:70]})")
        bad += not caught
    print(f"filter_wave mutants: {len(cases) - bad}/{len(cases)} caught")
    return 1 if bad else 0


def main(argv):
    texts = {name: open(path(name)).read() for name, _, _ in TRACES}
    svg = draw({k: parse(v, k) for k, v in texts.items()})
    if "--mutants" in argv:
        return mutants(texts, svg)
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT).read() != svg:
            print(f"filter_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/filter_wave.py")
            return 1
        print("filter_wave: picture up to date with both traces")
        return 0
    open(OUT, "w").write(svg)
    print(f"filter_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
