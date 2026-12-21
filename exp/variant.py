"""Floorplan variant for the congestion experiment (throwaway)."""
import re, sys, subprocess, pathlib
tgt, box, dens = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
p = pathlib.Path(f"targets/{tgt}.toml")
s = p.read_text()
w, h = (float(v) for v in re.search(r"die_um = \[([\d.]+), ([\d.]+)\]", s).groups())
cx, cy = round(w / 2), round(h / 2)
b = box / 2
s = re.sub(r"logic_box_um = \[[^\]]*\]", f"logic_box_um = [{cx-b:g}, {cy-b:g}, {cx+b:g}, {cy+b:g}]", s)
s = re.sub(r"density_pct = \d+", f"density_pct = {dens}", s, count=1)
p.write_text(s)
subprocess.run([sys.executable, "syn/targets/tapeout.py", "generate"], check=True)
print(re.search(r"logic_box_um = .*", s).group(0), "density", dens)
