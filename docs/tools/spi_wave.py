#!/usr/bin/env python3
"""spi_wave.py — draw docs/images/spi_wave.svg, the hardware SPI master
(docs/ROADMAP.md rank 3, src/periph/tp_spi.sv) in all four modes, from the
pins of a real simulation.

    python3 docs/tools/spi_wave.py --extract test/periph_trace.txt OUT
                                             cut the SPI frames out of make
                                             periph's pin trace into OUT
    python3 docs/tools/spi_wave.py            write the SVG
    python3 docs/tools/spi_wave.py --check    exit 1 if the SVG is stale
    python3 docs/tools/spi_wave.py --mutants  show the check catches broken copies

`make periph` runs sw/examples/periph_e2e.c on the Tiny Tapeout top built
with TIQORA_PERIPH_PLUS and records every change on the pins
(test/tb_periph.sv, +TRACE). Its first four SPI frames run modes 0, 1, 2
and 3 at divider 1 against the bench's SPI slave. --extract keeps, for each
of them, the first byte: every change of SCK (uo_out[2]), MOSI (uo_out[3]),
chip select (uo_out[6]) and MISO (ui_in[6]), in clocks after the chip
select fell. `make periph` compares that with docs/images/spi_trace.txt,
so the picture cannot drift from the RTL. The bytes printed under each
frame are decoded here from the drawn pins at the mode's sample edges, not
copied from the program.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "spi_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "spi_wave.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
COL = {"sck": "#ffd166", "mosi": "#4f8cff", "miso": "#3ddc97", "cs": "#ff5d73"}
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^frame ([0-3]) mode ([0-3]) t (\d+) sck ([01]) mosi ([01]) cs ([01]) miso ([01])$")
FRAMES = 4


def extract(path):
    """The first byte of the first four SPI frames, from make periph's trace."""
    uo, ui = 0x10, 0x08
    mode, ev = None, []
    for raw in open(path):
        f = raw.split()
        if not f:
            continue
        if f[0] == "W" and f[2] == "38":
            v = int(f[3], 16)
            if v & 1:                                   # enabled: bit 8 CPOL, bit 9 CPHA
                mode = ((v >> 8) & 1) << 1 | ((v >> 9) & 1)
        elif f[0] in "PI":
            if f[0] == "P":
                uo = int(f[2], 16)
            else:
                ui = int(f[2], 16)
            ev.append((int(f[1]), mode, (uo >> 2) & 1, (uo >> 3) & 1, (uo >> 6) & 1, (ui >> 6) & 1))
    out, k, i = [], 0, 0
    while k < FRAMES and i < len(ev):
        t, m, sck, mosi, cs, miso = ev[i]
        prev_cs = ev[i - 1][4] if i else 1
        if m is not None and cs == 0 and prev_cs == 1:
            t0, cpol, edges, last = t, m >> 1, 0, None
            j = i
            while j < len(ev) and edges < 16:
                tj, _, s, o, c, mi = ev[j]
                state = (s, o, c, mi)
                if state != last:
                    if last is not None and s != last[0]:
                        edges += 1
                    line = f"frame {k} mode {m} t {tj - t0} sck {s} mosi {o} cs {c} miso {mi}"
                    # pins that change on the same clock make one line
                    if out and out[-1].startswith(f"frame {k} mode {m} t {tj - t0} "):
                        out[-1] = line
                    else:
                        out.append(line)
                    last = state
                j += 1
            k, i = k + 1, j
        else:
            i += 1
    if k < FRAMES:
        raise SystemExit(f"spi_wave: found {k} SPI frames in {path}, need {FRAMES}")
    return "\n".join(out) + "\n"


def parse(text):
    fr = {}
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"spi_wave: trace line {n} is not a trace line: {line!r}")
        k, mode, t, s, o, c, mi = (int(x) for x in m.groups())
        f = fr.setdefault(k, dict(mode=mode, ev=[]))
        if f["mode"] != mode:
            raise SystemExit(f"spi_wave: trace line {n}: frame {k} changes mode")
        if f["ev"] and t <= f["ev"][-1][0]:
            raise SystemExit(f"spi_wave: trace line {n}: time does not move forward")
        f["ev"].append((t, s, o, c, mi))
    if sorted(fr) != list(range(FRAMES)) or sorted(f["mode"] for f in fr.values()) != [0, 1, 2, 3]:
        raise SystemExit("spi_wave: the trace must hold frames 0-3, one in each SPI mode")
    return fr


def decode(f):
    """MOSI and MISO bytes, sampled at the mode's sample edges (the edge
    leaving the idle level when CPHA = 0, the one returning to it when 1)."""
    cpol, cpha = f["mode"] >> 1, f["mode"] & 1
    mo = mi = n = 0
    edges = []
    prev = f["ev"][0]
    for e in f["ev"][1:]:
        if e[1] != prev[1]:
            leading = prev[1] == cpol
            if leading != bool(cpha):
                # sample on the levels just before this edge
                mo, mi, n = mo << 1 | prev[2], mi << 1 | prev[4], n + 1
                edges.append(e[0])
        prev = e
    if n != 8:
        raise SystemExit(f"spi_wave: frame in mode {f['mode']} has {n} sample edges, not 8")
    return mo, mi, edges


def draw(fr):
    w, h = 1200, 140 + 170 * FRAMES
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>The SPI master in its four modes, at the pins</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>first byte of each frame from make periph (test/tb_periph.sv against its SPI slave) · divider 1: SCK is clk / 4 · general builds only</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>dashed lines are the sample edges; the bytes are decoded from the drawn pins at those edges</text>"]
    x0, x1 = 210, 1150
    for k in range(FRAMES):
        f = fr[k]
        mo, mi, samp = decode(f)
        ev = f["ev"]
        t_lo = ev[1][0] - 4 if len(ev) > 1 else 0
        t_hi = ev[-1][0] + 6
        X = lambda t: x0 + (max(t, t_lo) - t_lo) * (x1 - x0) / (t_hi - t_lo)
        top = 112 + 170 * k
        cpol, cpha = f["mode"] >> 1, f["mode"] & 1
        b.append(f"<rect x='24' y='{top}' width='{w-48}' height='156' rx='12' fill='{CARD}' stroke='{EDGE}'/>")
        b.append(f"<text x='44' y='{top+28}' fill='{FG}' font-size='16' font-weight='700'>mode {f['mode']}</text>")
        b.append(f"<text x='44' y='{top+48}' fill='{DIM}' font-size='12'>CPOL {cpol} · CPHA {cpha}</text>")
        b.append(f"<text x='44' y='{top+76}' fill='{COL['mosi']}' font-size='12'>MOSI 0x{mo:02X}</text>")
        b.append(f"<text x='44' y='{top+94}' fill='{COL['miso']}' font-size='12'>MISO 0x{mi:02X}</text>")
        b.append(f"<text x='44' y='{top+122}' fill='{DIM}' font-size='11'>clocks {t_lo}–{t_hi}</text>")
        b.append(f"<text x='44' y='{top+138}' fill='{DIM}' font-size='11'>after CS fell</text>")
        for t in samp:
            b.append(f"<line x1='{X(t):.1f}' y1='{top+10}' x2='{X(t):.1f}' y2='{top+146}' stroke='{EDGE}' stroke-dasharray='3 3'/>")
        rows = [("cs", 3, "CS (low)"), ("sck", 1, "SCK"), ("mosi", 2, "MOSI"), ("miso", 4, "MISO")]
        for r, (name, idx, label) in enumerate(rows):
            yb = top + 34 + r * 32
            col = COL[name]
            b.append(f"<text x='{x0-12}' y='{yb+4}' fill='{col}' font-size='12' font-weight='600' text-anchor='end'>{label}</text>")
            pts, lvl = [], None
            for e in ev:
                y = yb - 9 if e[idx] else yb + 9
                if lvl is None:
                    pts.append(f"{X(t_lo):.1f},{y}")
                elif e[idx] != lvl:
                    pts.append(f"{X(e[0]):.1f},{yb - 9 if lvl else yb + 9}")
                    pts.append(f"{X(e[0]):.1f},{y}")
                lvl = e[idx]
            pts.append(f"{X(t_hi):.1f},{yb - 9 if lvl else yb + 9}")
            b.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{col}' stroke-width='2'/>")
    b.append(f"<text x='{w/2}' y='{h-14}' fill='{DIM}' font-size='12' text-anchor='middle'>the slave answers 0x3C + n to frame n's first byte; MOSI 0x5A, 0x6D, 0x80, 0x93 are what periph_e2e.c sends</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>SPI master, four modes (measured, make periph)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    lines = text.splitlines()
    i = next(n for n, l in enumerate(lines) if l.startswith("frame 1 ") and " sck 1 " in l)
    flip_sck = lines[:i] + [lines[i].replace(" sck 1 ", " sck 0 ")] + lines[i + 1:]
    j = next(n for n, l in enumerate(lines) if l.startswith("frame 0 ") and " mosi 1 " in l)
    flip_mosi = lines[:j] + [lines[j].replace(" mosi 1 ", " mosi 0 ")] + lines[j + 1:]
    cases = [
        ("the picture is edited by hand", text, svg.replace("MOSI 0x5A", "MOSI 0x5B", 1)),
        ("one SCK level is wrong in mode 1", "\n".join(flip_sck), svg),
        ("one MOSI level is wrong in mode 0", "\n".join(flip_mosi), svg),
        ("two frames claim the same mode", text.replace("frame 3 mode 3", "frame 3 mode 2"), svg),
        ("a trace line is garbled", text.replace(" miso ", " mis ", 1), svg),
        ("the trace is cut short", "\n".join(lines[:len(lines) // 2]), svg),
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
    print(f"spi_wave mutants: {len(cases) - bad}/{len(cases)} caught")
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
            print(f"spi_wave: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/spi_wave.py")
            return 1
        print("spi_wave: picture up to date with the trace")
        return 0
    open(OUT, "w").write(svg)
    print(f"spi_wave: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
