#!/usr/bin/env python3
"""uart_queue.py — draw docs/images/uart_queue.svg, the UART receive queue
(docs/ROADMAP.md rank 5) clock by clock, from a real simulation trace.

    python3 docs/tools/uart_queue.py            write the SVG
    python3 docs/tools/uart_queue.py --check    exit 1 if the SVG is stale
    python3 docs/tools/uart_queue.py --mutants  show the check catches broken copies

The trace, docs/images/uart_queue_trace.txt, is what `make uartq-periph`
writes (test/tb_uartq.sv, +TRACE): one line per clock in which a byte lands
or software reads UART_DATA, with the queue as it is after that clock. That
target fails if the bench's trace and this file ever differ, so the picture
cannot drift from the RTL. Nothing here is drawn by hand: every byte, pointer
and flag is a value the simulation printed.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACE = os.path.join(ROOT, "docs", "images", "uart_queue_trace.txt")
OUT = os.path.join(ROOT, "docs", "images", "uart_queue.svg")

BG, CARD, EDGE, FG, DIM = "#0b0e14", "#161b22", "#30363d", "#e9ecef", "#8b949e"
LAND, READ, BAD, PTR = "#c77dff", "#3ddc97", "#ff5d73", "#ffd166"
FONT = "font-family='Inter,Segoe UI,Helvetica,Arial,sans-serif'"
LINE = re.compile(r"^(\d+) land (\S+) read (\S+) level (\d) overrun (\d) rp (\d) wp (\d) slots (\S+) (\S+) (\S+) (\S+)$")

# the bench's three steps, by the first clock of each (test/tb_uartq.sv)
ROWS = [("1  five bytes land, nothing read: the fifth is dropped, the four kept are read oldest first", 0),
        ("2  four bytes, one read, a fifth byte: the read made room, so nothing drops", 10),
        ("3  full, and a read in the very clock a byte lands: the byte takes the freed slot", 20)]


def parse(text):
    ev = []
    for n, line in enumerate(text.splitlines(), 1):
        m = LINE.match(line.strip())
        if not m:
            raise SystemExit(f"uart_queue: {TRACE} line {n} is not a trace line: {line!r}")
        c, land, read, lvl, ovr, rp, wp, *slots = m.groups()
        ev.append(dict(clk=int(c), land=None if land == "--" else land.upper(),
                       read=None if read == "--" else read.upper(), level=int(lvl),
                       overrun=ovr == "1", rp=int(rp), wp=int(wp),
                       slots=[None if s == "xx" else s.upper() for s in slots]))
    return ev


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


def draw(ev):
    cols = 10
    cw, x0, top = 92, 56, 128
    rh = 330
    w = x0 * 2 + cols * cw
    h = top + rh * len(ROWS) + 46
    b = [f"<text x='{w/2}' y='44' fill='{FG}' font-size='26' font-weight='700' text-anchor='middle'>"
         "UART receive queue, clock by clock</text>",
         f"<text x='{w/2}' y='70' fill='{DIM}' font-size='14' text-anchor='middle'>"
         "four bytes, first in, first out · general builds (modes, peripherals, Basys 3) · the Tiny Tapeout tile keeps one byte</text>",
         f"<text x='{w/2}' y='92' fill='{DIM}' font-size='13' text-anchor='middle'>"
         "every value below is what the RTL simulation printed: make uartq-periph (test/tb_uartq.sv, 8 clocks per bit)</text>"]
    # legend
    lg = [(LAND, "byte lands"), (READ, "UART_DATA read (oldest byte)"), (PTR, "next to read"), (BAD, "overrun: a byte was dropped")]
    lx = x0
    for col, txt in lg:
        b.append(f"<rect x='{lx}' y='104' width='14' height='14' rx='3' fill='{col}'/>")
        b.append(f"<text x='{lx+20}' y='116' fill='{DIM}' font-size='13'>{esc(txt)}</text>")
        lx += 40 + 7.2 * len(txt)
    for r, (title, first) in enumerate(ROWS):
        last = ROWS[r + 1][1] if r + 1 < len(ROWS) else len(ev)
        y = top + r * rh
        b.append(f"<rect x='{x0-24}' y='{y}' width='{w-2*x0+48}' height='{rh-22}' rx='14' fill='{CARD}' stroke='{EDGE}'/>")
        b.append(f"<text x='{x0-6}' y='{y+28}' fill='{FG}' font-size='15' font-weight='600'>{esc(title)}</text>")
        for i, e in enumerate(ev[first:last]):
            prev = ev[first + i - 1]["level"] if first + i else 0
            cx = x0 + i * cw
            yy = y + 50
            # event label
            if e["land"]:
                b.append(f"<text x='{cx+cw/2-6}' y='{yy+4}' fill='{LAND}' font-size='13' font-weight='700' text-anchor='middle'>in {e['land']}</text>")
            if e["read"]:
                txt = f"out {e['read']}" if prev or e["land"] else "empty read"
                b.append(f"<text x='{cx+cw/2-6}' y='{yy+22}' fill='{READ if prev or e['land'] else DIM}' font-size='13' font-weight='700' text-anchor='middle'>{txt}</text>")
            b.append(f"<text x='{cx+cw/2-6}' y='{yy+40}' fill='{DIM}' font-size='11' text-anchor='middle'>clock {e['clk']}</text>")
            # four slots, slot 0 at the top
            live = set((e["rp"] + k) % 4 for k in range(e["level"]))
            for s in range(4):
                sy = yy + 54 + s * 34
                full = s in live
                fill = "#2a1f3d" if full else BG
                stroke = PTR if (s == e["rp"] and e["level"]) else EDGE
                sw = 3 if stroke == PTR else 1.5
                b.append(f"<rect x='{cx+8}' y='{sy}' width='{cw-28}' height='28' rx='6' fill='{fill}' stroke='{stroke}' stroke-width='{sw}'/>")
                val = e["slots"][s]
                if val:
                    col = FG if full else "#4a5160"
                    b.append(f"<text x='{cx+cw/2-6}' y='{sy+19}' fill='{col}' font-size='14' font-family='ui-monospace,Menlo,monospace' text-anchor='middle'>{val}</text>")
            # level bar
            by = yy + 54 + 4 * 34 + 8
            for k in range(4):
                col = LAND if k < e["level"] else EDGE
                b.append(f"<rect x='{cx+8+k*((cw-28)/4)}' y='{by}' width='{(cw-28)/4-3}' height='8' rx='2' fill='{col}'/>")
            b.append(f"<text x='{cx+cw/2-6}' y='{by+26}' fill='{DIM}' font-size='12' text-anchor='middle'>level {e['level']}</text>")
            if e["overrun"]:
                b.append(f"<rect x='{cx+8}' y='{by+34}' width='{cw-28}' height='20' rx='10' fill='{BAD}'/>")
                b.append(f"<text x='{cx+cw/2-6}' y='{by+48}' fill='{BG}' font-size='11' font-weight='700' text-anchor='middle'>OVERRUN</text>")
    b.append(f"<text x='{w/2}' y='{h-18}' fill='{DIM}' font-size='12' text-anchor='middle'>"
             "slots are a ring: bytes keep their slot, the yellow outline moves. Grey bytes were read and wait to be overwritten.</text>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' {FONT}>"
            f"<title>UART receive queue, clock by clock (measured, make uartq-periph)</title>"
            f"<rect width='{w}' height='{h}' rx='16' fill='{BG}'/>{''.join(b)}</svg>\n")


def mutants(text, svg):
    """Each broken copy must fail: the check is only worth what it catches."""
    lines = text.splitlines()
    cases = [
        ("a byte in the picture is edited by hand", text, svg.replace(">A2<", ">A7<", 1)),
        ("the trace gains a byte the picture does not show", text.replace("land a2", "land a7", 1), svg),
        ("the overrun badge is dropped", text, svg.replace("OVERRUN<", "<", 1)),
        ("a trace line is garbled", "\n".join(lines[:3] + ["82 land a0"] + lines[4:]), svg),
        ("the trace loses its last step", "\n".join(lines[:15]), svg),
    ]
    bad = 0
    for name, t, pic in cases:
        try:
            ev = parse(t)
            caught = len(ev) < ROWS[-1][1] + 1 or draw(ev) != pic
            why = "picture and trace differ" if caught else ""
        except SystemExit as e:
            caught, why = True, str(e)
        print(f"  {'caught' if caught else 'MISSED'}  {name}  ({why[:70]})")
        bad += not caught
    print(f"uart_queue mutants: {len(cases) - bad}/{len(cases)} caught")
    return 1 if bad else 0


def main(argv):
    text = open(TRACE).read()
    ev = parse(text)
    if len(ev) < ROWS[-1][1] + 1:
        raise SystemExit(f"uart_queue: {TRACE} has {len(ev)} events, fewer than the three steps need")
    svg = draw(ev)
    if "--mutants" in argv:
        return mutants(text, svg)
    if "--check" in argv:
        if not os.path.exists(OUT) or open(OUT).read() != svg:
            print(f"uart_queue: {os.path.relpath(OUT, ROOT)} is stale or hand-edited: run python3 docs/tools/uart_queue.py")
            return 1
        print(f"uart_queue: picture up to date ({len(ev)} clocks from the trace)")
        return 0
    open(OUT, "w").write(svg)
    print(f"uart_queue: wrote {os.path.relpath(OUT, ROOT)} ({len(svg)//1024} KB, {len(ev)} clocks)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
