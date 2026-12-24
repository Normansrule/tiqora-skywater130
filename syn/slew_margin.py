#!/usr/bin/env python3
"""How far the routed design is from the 0.75 ns slew target, at every corner.

The flow's own checks (checks.rpt, the G4 gate) list only the pins over the
limit, so a passing run says nothing about how close it came. This reruns the
signoff STA view of the final layout (final odb + extracted SPEF + final SDC,
the corner's liberty files from the flow's own config) in the LibreLane
container that built it and prints, per corner, the worst slew pins and how
many pins sit within 10% / 20% of the limit. Report only; it never fails.

    python3 syn/slew_margin.py runs/wokwi [--image IMAGE] [--top N]
"""
import argparse, fnmatch, glob, json, os, subprocess, sys, tempfile

LIMIT = 0.75  # ns, the flow's max transition target (G4)
CORNERS = ["max_ss_100C_1v60", "nom_ss_100C_1v60", "min_ss_100C_1v60",
           "max_tt_025C_1v80", "nom_tt_025C_1v80", "min_tt_025C_1v80",
           "max_ff_n40C_1v95", "nom_ff_n40C_1v95", "min_ff_n40C_1v95"]

# Every pin's worst slew over rise/fall, sorted, as "TPSLEW <slew> <pin>" lines.
TCL = r"""
foreach lib {%(libs)s} { read_liberty $lib }
read_db %(odb)s
read_sdc %(sdc)s
read_spef %(spef)s
puts "TPCHECK begin"
report_check_types -max_slew -max_capacitance -max_fanout
puts "TPCHECK end"
set rows {}
foreach pin [get_pins -hierarchical *] {
  set w 0.0
  foreach p {slew_max_rise slew_max_fall} {
    if {![catch {get_property $pin $p} v] && [string is double -strict $v] && $v > $w} { set w $v }
  }
  lappend rows [list $w [get_full_name $pin]]
}
foreach port [get_ports *] {
  set w 0.0
  foreach p {slew_max_rise slew_max_fall} {
    if {![catch {get_property $port $p} v] && [string is double -strict $v] && $v > $w} { set w $v }
  }
  lappend rows [list $w [get_full_name $port]]
}
foreach r [lsort -real -decreasing -index 0 $rows] { puts "TPSLEW [lindex $r 0] [lindex $r 1]" }
"""


def last_step(run, name):
    d = glob.glob(os.path.join(run, f"*-{name}"))
    return sorted(d, key=lambda p: int(os.path.basename(p).split("-")[0]))[-1] if d else None


def corner_libs(cfg, corner):
    for pat, libs in cfg["LIB"].items():
        if fnmatch.fnmatch(corner, pat):
            return libs
    raise SystemExit(f"no LIB entry matches {corner}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--image", default="ghcr.io/librelane/librelane:3.0.14")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    run = os.path.abspath(a.run)
    sta = last_step(run, "openroad-stapostpnr")
    if sta is None:
        print("no post-PnR STA step: the flow did not finish")
        return 0
    cfg = json.load(open(os.path.join(sta, "config.json")))
    design = cfg["DESIGN_NAME"]
    odb = glob.glob(os.path.join(run, "final", "odb", "*.odb"))[0]
    sdc = glob.glob(os.path.join(run, "final", "sdc", "*.sdc"))[0]
    lim = [l for l in open(sdc) if "set_max_transition" in l]
    print(f"final SDC: {lim[0].strip() if lim else 'no set_max_transition line'}; margin below is against {LIMIT} ns")
    home = os.path.expanduser("~")
    print(f"| corner | worst slew (ns) | pin | margin to {LIMIT} ns | pins > {0.9 * LIMIT:.3f} | pins > {0.8 * LIMIT:.3f} |")
    print("|---|---:|---|---:|---:|---:|")
    details = []
    for c in CORNERS:
        spef = os.path.join(run, "final", "spef", c.split("_")[0], f"{design}.{c.split('_')[0]}.spef")
        libs = " ".join(corner_libs(cfg, c))
        with tempfile.NamedTemporaryFile("w", suffix=".tcl", dir=run, delete=False) as f:
            f.write(TCL % dict(libs=libs, odb=odb, sdc=sdc, spef=spef))
            tcl = f.name
        cmd = ["docker", "run", "--rm", "-v", f"{home}:{home}", "-v", f"{run}:{run}", "-w", run,
               a.image, "openroad", "-no_init", "-no_splash", "-exit", tcl]
        p = subprocess.run(cmd, capture_output=True, text=True)
        os.unlink(tcl)
        rows, check = [], []
        on = False
        for line in p.stdout.splitlines():
            if line.startswith("TPSLEW "):
                _, v, pin = line.split(" ", 2)
                rows.append((float(v), pin))
            elif line.startswith("TPCHECK"):
                on = line.endswith("begin")
            elif on:
                check.append(line)
        if not rows or rows[0][0] <= 0.0:
            print(f"| {c} | n/a | openroad exit {p.returncode}, {len(rows)} pins read | | | |")
            details.append((c, [], check, p.stdout[-3000:] + p.stderr[-3000:]))
            continue
        w, pin = rows[0]
        n90 = sum(1 for v, _ in rows if v > 0.9 * LIMIT)
        n80 = sum(1 for v, _ in rows if v > 0.8 * LIMIT)
        print(f"| {c} | {w:.3f} | {pin} | {LIMIT - w:+.3f} | {n90} | {n80} |")
        details.append((c, rows[:a.top], check, ""))
    for c, top, check, err in details:
        print(f"::group::{c}: worst {a.top} pins and report_check_types", file=sys.stderr)
        for v, pin in top:
            print(f"  {v:.4f} {pin}", file=sys.stderr)
        print("\n".join(check), file=sys.stderr)
        if err:
            print(err, file=sys.stderr)
        print("::endgroup::", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
