#!/usr/bin/env python3
"""roadmap_area.py — measured sky130 cost of the docs/ROADMAP.md candidates.

    python3 syn/roadmap/roadmap_area.py LIB [SERIAL_TREE]

LIB is sky130_fd_sc_hd__tt_025C_1v80.lib. SERIAL_TREE, if given, is a checkout
of Normansrule/tinytapeout-tiqora whose src/sync is byte-identical to this
one's (make shared); its candidates are measured on its own top too.

Nothing here changes the chip. Each "whole-top" case copies src/ and syn/ of a
tree to a scratch directory, applies a few textual edits (a prototype of the
feature, written only to be synthesised), and runs that tree's own
syn/area_sky130.sh. Each "block" case synthesises one prototype module alone
with the same flow as syn/periph_area.sh. The prototypes are cost models,
not verified designs: none of them is simulated.
"""
import os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))

# Periodic deadlines: each deadline channel gets a period register; when it
# fires with a period other than 0 it re-arms itself period ticks later instead
# of disarming. The period is written here by the PW store with the channel
# number in arm_sel, which stands in for a new register's decode.
PERIODIC32 = [
    ("src/sync/sync_compare.sv",
     "            always_ff @(posedge clk) begin\n                if (rst) begin\n                    armed[i]       <= 1'b0;",
     "            logic [31:0] period;\n"
     "            always_ff @(posedge clk) if (rst) period <= 32'd0; else if (pw_we && arm_sel == i[1:0]) period <= pw_in;\n"
     "            always_ff @(posedge clk) begin\n                if (rst) begin\n                    armed[i]       <= 1'b0;"),
    ("src/sync/sync_compare.sv",
     "                end else if (armed[i] && reached) begin\n                    armed[i]       <= 1'b0;\n                end",
     "                end else if (armed[i] && reached) begin\n"
     "                    if (period != 32'd0) deadline_m1[i] <= deadline_m1[i] + period;\n"
     "                    else                 armed[i]       <= 1'b0;\n                end"),
]
PERIODIC16 = [(f, a, b.replace("logic [31:0] period;", "logic [15:0] period;")
                      .replace("period <= 32'd0", "period <= 16'd0")
                      .replace("period <= pw_in;", "period <= pw_in[15:0];")
                      .replace("period != 32'd0", "period != 16'd0")
                      .replace("deadline_m1[i] + period;", "deadline_m1[i] + {16'd0, period};"))
              for f, a, b in PERIODIC32]

TOPS = {
    "tiqora": {
        "base": [],
        "capture glitch filter (FILTW = 2)": [("src/tp_soc.sv", "parameter int          FILTW    = 0,", "parameter int          FILTW    = 2,")],
        "periodic deadlines, 32-bit period": PERIODIC32,
        "periodic deadlines, 16-bit period": PERIODIC16,
    },
    "serial": {
        "base": [],
        "capture glitch filter (FILTW = 2)": [("src/tt_um_normansrule_tiqora_serial.sv", ".FILTW(0)", ".FILTW(2)")],
        "periodic deadlines, 32-bit period": PERIODIC32,
        "periodic deadlines, 16-bit period": PERIODIC16,
    },
}

# an 8-bit variant of tp_pwm: the same module with 8-bit TOP, DUTY and counter
PWM8 = [("logic [15:0] top_s, duty_s, top_a, duty_a, cnt;", "logic [7:0] top_s, duty_s, top_a, duty_a, cnt;"),
        ("top_s  <= 16'd0;", "top_s  <= 8'd0;"), ("duty_s <= 16'd0;", "duty_s <= 8'd0;"),
        ("top_s  <= wdata[15:0];", "top_s  <= wdata[7:0];"), ("duty_s <= wdata[31:16];", "duty_s <= wdata[23:16];"),
        ("cnt    <= 16'd0;\n                top_a  <= rst ? 16'd0 : top_s;\n                duty_a <= rst ? 16'd0 : duty_s;",
         "cnt    <= 8'd0;\n                top_a  <= rst ? 8'd0 : top_s;\n                duty_a <= rst ? 8'd0 : duty_s;"),
        ("cnt    <= 16'd0;\n                        top_a", "cnt    <= 8'd0;\n                        top_a"),
        ("cnt <= cnt + 16'd1;", "cnt <= cnt + 8'd1;"),
        ("assign ch_q[32*i +: 32] = {duty_s, top_s};", "assign ch_q[32*i +: 32] = {8'd0, duty_s, 8'd0, top_s};")]


def top_area(tree, edits, lib):
    d = tempfile.mkdtemp()
    try:
        for sub in ("src", "syn"):
            shutil.copytree(os.path.join(tree, sub), os.path.join(d, sub))
        for f, a, b in edits:
            p = os.path.join(d, f)
            s = open(p).read()
            if s.count(a) != 1:
                return "edit does not apply to %s" % f
            open(p, "w").write(s.replace(a, b))
        r = subprocess.run(["bash", "syn/area_sky130.sh", lib], cwd=d, capture_output=True, text=True)
        m = re.search(r"cells (\d+)\s+flip-flops (\d+)\s+cell area ([\d,]+)", r.stdout)
        return float(m.group(3).replace(",", "")) if m else "synthesis failed"
    finally:
        shutil.rmtree(d)


def block_area(module, path, lib):
    d = tempfile.mkdtemp()
    try:
        subprocess.run(["python3", "syn/dont_use.py", lib, os.path.join(d, "lib")], cwd=ROOT,
                       capture_output=True, check=True)
        subprocess.run(["yosys", "-q", "-p", "read_verilog -sv %s; synth -top %s -flatten; "
                        "dfflibmap -liberty %s/lib; abc -liberty %s/lib; opt_clean; "
                        "tee -o %s/stat.txt stat -liberty %s/lib" % (path, module, d, d, d, d)],
                       capture_output=True)
        t = open(os.path.join(d, "stat.txt")).read()
        return float(re.findall(r"Chip area for (?:top )?module .*?: ([0-9.]+)", t)[-1])
    finally:
        shutil.rmtree(d)


def main():
    lib = sys.argv[1]
    trees = {"tiqora": ROOT}
    if len(sys.argv) > 2:
        trees["serial"] = os.path.abspath(sys.argv[2])
    print("yosys: %s" % subprocess.run(["yosys", "-V"], capture_output=True, text=True).stdout.split("(")[0].strip())
    for name, tree in trees.items():
        base = None
        for case, edits in TOPS[name].items():
            a = top_area(tree, edits, lib)
            if case == "base":
                base = a
                print("%-7s %-36s %9.0f um^2" % (name, case, a))
            elif isinstance(a, float):
                print("%-7s %-36s %9.0f um^2  (+%.0f um^2, +%.1f%%)" % (name, case, a, a - base, 100 * (a / base - 1)))
            else:
                print("%-7s %-36s %s" % (name, case, a))
    d = tempfile.mkdtemp()
    try:
        s = open(os.path.join(ROOT, "src/periph/tp_pwm.sv")).read().replace("module tp_pwm", "module pwm8_proto") \
            .replace("endmodule : tp_pwm", "endmodule : pwm8_proto")
        for a, b in PWM8:
            assert s.count(a) == 1, a
            s = s.replace(a, b)
        open(os.path.join(d, "pwm8_proto.sv"), "w").write(s)
        for module, path in (("spi_proto", os.path.join(HERE, "spi_proto.sv")),
                             ("fifo_proto", os.path.join(HERE, "fifo_proto.sv")),
                             ("pwm8_proto", os.path.join(d, "pwm8_proto.sv"))):
            print("block   %-36s %9.0f um^2" % (module, block_area(module, path, lib)))
    finally:
        shutil.rmtree(d)


if __name__ == "__main__":
    main()
