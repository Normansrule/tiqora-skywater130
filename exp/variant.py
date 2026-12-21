"""Apply one openframe wrapper DRT experiment variant (throwaway, exp branch only)."""
import json, re, sys, pathlib
v = sys.argv[1]
root = pathlib.Path(".")
tpl = root / "targets/.upstream/openframe.template.def"
cfgp = root / "targets/openframe-sky130/wrapper.json"
cfg = json.loads(cfgp.read_text())
text = tpl.read_text()
DIE_X, DIE_Y = 3166630, 4766630

def pins(fn):
    out = []
    for line in text.splitlines(keepends=True):
        m = re.match(r"(\s*\+ LAYER (met\d) )\( (-?\d+) (-?\d+) \) \( (-?\d+) (-?\d+) \)(\s*\+ PLACED )\( (-?\d+) (-?\d+) \)(.*)$", line.rstrip("\n"))
        if m:
            pre, layer, x0, y0, x1, y1, mid, px, py, post = m.groups()
            r = fn(layer, int(x0), int(y0), int(x1), int(y1), int(px), int(py))
            if r:
                x0, y0, x1, y1, px, py = r
                line = f"{pre}( {x0} {y0} ) ( {x1} {y1} ){mid}( {px} {py} ){post}\n"
        out.append(line)
    return "".join(out)

def cf(layer, x0, y0, x1, y1, px, py):
    # ChipFoundry / Tiny Tapeout geometry: side met3 pins reach 0.30 um into the die
    if layer == "met3" and x0 == -1140 and x1 == 1140 and px == -860:
        return (-1150, y0, 1150, y1, -850, py)
    if layer == "met3" and x0 == -1140 and x1 == 1140 and px == DIE_X + 860:
        return (-1150, y0, 1150, y1, DIE_X + 850, py)
    return None

def deep(layer, x0, y0, x1, y1, px, py):
    # every edge pin extended to 2.4 um inside the die, outer edge kept
    if px < 0:      # left
        return (x0, y0, x1 + 2120, y1, px, py)
    if px > DIE_X:  # right
        return (x0 - 2120, y0, x1, y1, px, py)
    if py < 0:      # bottom
        return (x0, y0, x1, y1 + 2120, px, py)
    if py > DIE_Y:  # top
        return (x0, y0 - 2120, x1, y1, px, py)
    return None

def ext(d):
    def f(layer, x0, y0, x1, y1, px, py):
        if px < 0:
            return (x0, y0, x1 + d, y1, px, py)
        if px > DIE_X:
            return (x0 - d, y0, x1, y1, px, py)
        if py < 0:
            return (x0, y0, x1, y1 + d, px, py)
        if py > DIE_Y:
            return (x0, y0 - d, x1, y1, px, py)
        return None
    return f

tracks = """li1 X 0.23 0.46
li1 Y 0.17 0.34
met1 X 0.17 0.34
met1 Y 0.17 0.34
met2 X 0.23 0.46
met2 Y 0.23 0.46
met3 X 0.34 0.68
met3 Y 0.25 0.68
met4 X 0.23 0.92
met4 Y 0.46 0.92
met5 X 1.70 3.40
met5 Y 1.70 3.40
"""
if v in ("B", "D"):
    text = pins(cf)
if v == "E":
    text = pins(deep)
if v == "G":
    text = pins(ext(500))
if v == "H":
    text = pins(ext(200))
if v in ("C", "D"):
    p = root / "targets/openframe-sky130/exp.tracks"
    p.write_text(tracks)
    cfg["FP_TRACKS_INFO"] = "dir::exp.tracks"
if v == "F":
    cfg["RT_MAX_LAYER"] = "met4"
tpl.write_text(text)
cfgp.write_text(json.dumps(cfg, indent=4) + "\n")
print("variant", v, "applied")
