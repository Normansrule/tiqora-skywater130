"""Summarise an OpenROAD detailed-routing DRC report (throwaway)."""
import re, sys, collections
txt = open(sys.argv[1]).read()
viol = re.findall(r"violation type: (.*?)\n\s*srcs:(.*?)\n.*?bbox = \( ([\d.]+), ([\d.]+) \) - \( ([\d.]+), ([\d.]+) \) on Layer (\S+)", txt, re.S)
print("violations", len(viol))
by = collections.Counter((v[0], v[6]) for v in viol); print("type/layer", by.most_common(12))
tiles = collections.Counter((int(float(v[2]) // 100 * 100), int(float(v[3]) // 100 * 100)) for v in viol)
print("per 100 um tile", tiles.most_common(25))
kinds = collections.Counter()
nets = collections.Counter()
for v in viol:
    srcs = v[1].split()
    kinds[" + ".join(sorted(s.split(":")[0] + (":" + s.split(":")[1] if s.split(":")[1] in ("vccd1", "vssd1", "VPWR", "VGND") else "") for s in srcs))] += 1
    for s in srcs: nets[s] += 1
print("source kinds", kinds.most_common(12))
print("sources", nets.most_common(30))
for v in viol[:40]: print(" ", v[0], v[1].strip(), v[2], v[3], v[4], v[5], v[6])
