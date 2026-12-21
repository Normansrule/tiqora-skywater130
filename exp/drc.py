"""Summarise an OpenROAD detailed-routing DRC report (throwaway)."""
import re, sys, collections
viol = []
cur = {}
for line in open(sys.argv[1]):
    line = line.strip()
    if line.startswith("violation type:"):
        cur = {"type": line.split(":", 1)[1].strip()}
    elif line.startswith("srcs:"):
        cur["srcs"] = line.split(":", 1)[1].split()
    elif line.startswith("bbox ="):
        m = re.match(r"bbox = \(\s*([-\d.]+),\s*([-\d.]+)\s*\) - \(\s*([-\d.]+),\s*([-\d.]+)\s*\) on Layer (\S+)", line)
        if m and "type" in cur:
            cur["box"] = [float(m.group(i)) for i in range(1, 5)]
            cur["layer"] = m.group(5)
            viol.append(cur)
            cur = {}
print("violations", len(viol))
print("type/layer", collections.Counter((v["type"], v["layer"]) for v in viol).most_common(12))
print("per 50 um tile", collections.Counter((int(v["box"][0] // 50 * 50), int(v["box"][1] // 50 * 50)) for v in viol).most_common(25))
print("per 100 um tile", collections.Counter((int(v["box"][0] // 100 * 100), int(v["box"][1] // 100 * 100)) for v in viol).most_common(25))
kinds = collections.Counter(); nets = collections.Counter()
for v in viol:
    s = v.get("srcs", [])
    kinds[" + ".join(sorted(x if x.split(":")[-1] in ("vccd1", "vssd1") else x.split(":")[0] for x in s))] += 1
    nets.update(s)
print("source kinds", kinds.most_common(12))
print("sources", nets.most_common(30))
for v in viol[:0]: print(" ", v["type"], " ".join(v.get("srcs", [])), v["box"], v["layer"])
