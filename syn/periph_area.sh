#!/usr/bin/env bash
# periph_area.sh — sky130 cell area of each TIQORA_PERIPH_PLUS block (the
# watchdog, the PWM channels, the SPI master), and of
# the Tiny Tapeout top with and without the define.
#
# The same measurement as syn/area_sky130.sh (Yosys synth -flatten, dfflibmap
# and abc onto sky130_fd_sc_hd tt_025C_1v80, the cells the flow excludes
# marked dont_use by syn/dont_use.py), run on each block alone, then the
# whole top twice. A block alone has no neighbours to share logic with, so
# its number is close to, not exactly, its share of the top's difference.
#
# usage:  bash syn/periph_area.sh [path/to/sky130_fd_sc_hd__tt_025C_1v80.lib]
set -euo pipefail
cd "$(dirname "$0")/.."
LIB="${1:-}"
if [ -z "$LIB" ]; then
    LIB=$(find "$HOME" ${PDK_ROOT:+"$PDK_ROOT"} -name 'sky130_fd_sc_hd__tt_025C_1v80.lib' -path '*sky130A*' 2>/dev/null | head -1)
fi
[ -f "$LIB" ] || { echo "error: no sky130_fd_sc_hd__tt_025C_1v80.lib found; pass it as the argument" >&2; exit 2; }
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
python3 syn/dont_use.py "$LIB" "$WORK/lib" >/dev/null

block() {   # block MODULE FILE
    yosys -q -p "read_verilog -sv -DTIQORA_PERIPH_PLUS $2; synth -top $1 -flatten;
        dfflibmap -liberty $WORK/lib; abc -liberty $WORK/lib; opt_clean;
        tee -o $WORK/$1.txt stat -liberty $WORK/lib" >/dev/null 2>&1
    area=$(grep -oP "Chip area for (top )?module .*?: \K[0-9.]+" "$WORK/$1.txt" | tail -1)
    cells=$(grep -oP "Number of cells:\s+\K[0-9]+" "$WORK/$1.txt" | tail -1)
    flops=$(grep -E "sky130_fd_sc_hd__(dfxtp|dfrtp|dfrbp|dfstp|dfsbp|dfbbp|edfxtp|sdf)" "$WORK/$1.txt" \
            | awk '{for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+$/) { s += $i; break }} END {print s+0}')
    printf '%-10s cells %5s   flip-flops %4s   cell area %9.1f um^2\n' "$1" "$cells" "$flops" "$area"
}
echo "yosys: $(yosys -V | grep -oP 'Yosys \S+')   library: $(basename "$LIB")"
block tp_wdog src/periph/tp_wdog.sv
block tp_pwm  src/periph/tp_pwm.sv
block tp_spi  src/periph/tp_spi.sv
off=$(bash syn/area_sky130.sh "$LIB" 2>/dev/null | grep -oP 'cell area \K[0-9,]+' | tr -d ,)
on=$(PLUS=1 bash syn/area_sky130.sh "$LIB" 2>/dev/null | grep -oP 'cell area \K[0-9,]+' | tr -d ,)
python3 - "$off" "$on" <<'PY'
import sys
off, on = float(sys.argv[1]), float(sys.argv[2])
tile = 508.76 * 225.76
print(f"tile top, define off: {off:9,.0f} um^2  {100*off/tile:4.1f}% of the 3x2 tile")
print(f"tile top, define on:  {on:9,.0f} um^2  {100*on/tile:4.1f}% of the 3x2 tile  (+{on-off:,.0f} um^2, +{100*(on/off-1):.1f}%)")
PY
