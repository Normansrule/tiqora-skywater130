// tb_period.sv — periodic deadlines (docs/ROADMAP.md rank 4).
//
// Built three times (make period): the Tiny Tapeout tile (no define) and
// TIQORA_MODES and TIQORA_PERIPH_PLUS. The bench drives the timing unit's
// Xpulse port directly (it forces the core's outputs into the unit, so no
// program is needed) and checks the core's decoder on the TPER encoding.
//   general builds:
//     TPER is legal; with rs2 = x16 (not in RV32E) it is not
//     channel 0 armed at T with period 50 fires at T, T+50, ... T+200: the
//       pin rises on exactly those timebase values, LATE stays 0, and the
//       channel stays armed
//     channel 1 at its own period, untouched by channel 0's
//     TPER 0 makes the next firing the last; the channel disarms
//     armed in the past: the first firing is late (LATE), the rest land on
//       the deadline plus whole periods
//   tile: TPER is illegal; a forced TPER does nothing (one firing, disarmed)
// +TRACE=file writes one line per trigger edge for docs/tools/period_wave.py.
`timescale 1ns/1ps
`default_nettype none
module tb_period;
`ifdef TIQORA_MODES
    localparam bit PER = 1;
`elsif TIQORA_PERIPH_PLUS
    localparam bit PER = 1;
`else
    localparam bit PER = 0;
`endif
    localparam logic [2:0] F3_ARM = 3'b100, F3_CTL = 3'b111;
    localparam logic [6:0] SUB_PW = 7'd3, SUB_PER = 7'd4;

    reg clk = 0, rst_n = 0;
    wire [7:0] uo_out, uio_out, uio_oe;
    integer errors = 0;
    always #5 clk = ~clk;

    tt_um_normansrule_tiqora dut (
        .ui_in(8'h00), .uo_out(uo_out), .uio_in(8'h00),
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

    task automatic chk(input logic cond, input string msg);
        if (cond) $display("  ok    %s", msg);
        else begin $display("  FAIL  %s", msg); errors = errors + 1; end
    endtask

    // one Xpulse operation into the timing unit, for one clock. Icarus
    // forces the unit's input ports to live bench registers; Verilator
    // cannot force a module input, so there the core's own registers
    // behind those ports (mar, mdr, f3, f7) are forced with each
    // operation's values
    reg        x_valid = 0;
    reg [2:0]  x_op = 0;
    reg [6:0]  x_sub = 0;
    reg [31:0] x_rs1 = 0, x_rs2 = 0;
    task xp(input logic [2:0] op, input logic [6:0] sub,
                      input logic [31:0] rs1, input logic [31:0] rs2);
        @(negedge clk);
        x_valid = 1; x_op = op; x_sub = sub; x_rs1 = rs1; x_rs2 = rs2;
`ifdef VERILATOR
        force dut.u_soc.g_cpu.u_core.t_op    = op;
        force dut.u_soc.g_cpu.u_core.t_sub   = sub;
        force dut.u_soc.g_cpu.u_core.mar     = rs1;
        force dut.u_soc.g_cpu.u_core.mdr     = rs2;
        force dut.u_soc.g_cpu.u_core.t_valid = 1'b1;
`endif
        @(negedge clk);
        x_valid = 0;
`ifdef VERILATOR
        force dut.u_soc.g_cpu.u_core.t_valid = 1'b0;
`endif
    endtask

    // rising edges of the two trigger outputs, stamped with the timebase
    wire [31:0] now  = dut.u_soc.u_sync.t_now;
    wire [1:0]  trig = dut.u_soc.u_sync.trig_pin;
    wire [1:0]  arm  = dut.u_soc.u_sync.armed;
    wire        late = dut.u_soc.u_sync.late;
    logic [1:0] trig_q = 0;
    logic [31:0] edges0 [$], edges1 [$];
    integer tf = 0;
    string tname;
    initial if ($value$plusargs("TRACE=%s", tname)) tf = $fopen(tname, "w");
    // sampled mid-cycle, after every register has settled: race-free in
    // both Icarus and Verilator
    always @(negedge clk) begin
        if (trig[0] && !trig_q[0]) begin
            edges0.push_back(now);
            if (tf != 0) $fdisplay(tf, "ch 0 rise %0d armed %0b late %0b", now, arm[0], late);
        end
        if (trig[1] && !trig_q[1]) begin
            edges1.push_back(now);
            if (tf != 0) $fdisplay(tf, "ch 1 rise %0d armed %0b late %0b", now, arm[1], late);
        end
        trig_q = trig;
    end

    // the core's decoder, on an instruction placed in its ir
    function automatic logic [31:0] enc_tper(input logic [4:0] rs1, input logic [4:0] rs2);
        return {SUB_PER, rs2, rs1, F3_CTL, 5'd0, 7'h0B};
    endfunction

    integer k;
    logic [31:0] t0;
    string msg;
    integer k1;
    initial begin
        repeat (4) @(negedge clk);
        rst_n = 1;
        repeat (4) @(negedge clk);
        // the core keeps running from an empty flash; hold its ir and drive
        // the unit's instruction port from the bench from here on
        force dut.u_soc.g_cpu.u_core.ir = enc_tper(5'd1, 5'd2);
        // (a string from ?: prints empty in Icarus, so pick it with an if)
        if (PER) msg = "TPER x1, x2 decodes as legal";
        else     msg = "TPER traps as illegal on the tile";
        #1 chk(dut.u_soc.g_cpu.u_core.legal == PER, msg);
        force dut.u_soc.g_cpu.u_core.ir = enc_tper(5'd1, 5'd16);
        #1 chk(dut.u_soc.g_cpu.u_core.legal == 1'b0, "TPER with rs2 = x16 (not in RV32E) is illegal");
        release dut.u_soc.g_cpu.u_core.ir;
`ifdef VERILATOR
        force dut.u_soc.g_cpu.u_core.t_valid = 1'b0;
`else
        force dut.u_soc.u_sync.t_valid = x_valid;
        force dut.u_soc.u_sync.t_op    = x_op;
        force dut.u_soc.u_sync.t_sub   = x_sub;
        force dut.u_soc.u_sync.t_rs1   = x_rs1;
        force dut.u_soc.u_sync.t_rs2   = x_rs2;
`endif

        xp(F3_CTL, SUB_PW, 32'd4, 0);                  // 4-tick pulses
        xp(F3_CTL, SUB_PER, 32'd50, 32'd0);            // channel 0: every 50 ticks
        xp(F3_CTL, SUB_PER, 32'd70, 32'd1);            // channel 1: every 70 ticks
        t0 = now + 32'd100;
        xp(F3_ARM, 0, t0, 32'd0);
        xp(F3_ARM, 0, t0 + 32'd20, 32'd1);
        wait (now == t0 + 32'd210);
        @(negedge clk);
        if (PER) begin
            chk(edges0.size() == 5, $sformatf("channel 0 fired %0d times by T+210 (want 5)", edges0.size()));
            for (k = 0; k < edges0.size() && k < 5; k++)
                chk(edges0[k] == t0 + 50 * k, $sformatf("channel 0 firing %0d lands on T+%0d exactly", k, edges0[k] - t0));
            chk(edges1.size() == 3, $sformatf("channel 1 fired %0d times by T+210 (want 3)", edges1.size()));
            for (k = 0; k < edges1.size() && k < 3; k++)
                chk(edges1[k] == t0 + 20 + 70 * k, $sformatf("channel 1 firing %0d lands on T+%0d exactly", k, edges1[k] - t0));
            chk(arm == 2'b11, "both periodic channels stay armed");
            chk(late == 1'b0, "LATE stays 0: every firing was on its programmed tick");
            // period 0: the next firing is the last
            xp(F3_CTL, SUB_PER, 32'd0, 32'd0);
            wait (now == t0 + 32'd320);
            @(negedge clk);
            chk(edges0.size() == 6 && edges0[5] == t0 + 250, "after TPER 0 channel 0 fires once more, at T+250");
            chk(arm[0] == 1'b0, "and then disarms");
            chk(arm[1] == 1'b1 && edges1.size() == 5, "channel 1 keeps its own period");
            // a deadline already in the past: the first firing is late, and
            // the ones after it still land on the deadline plus whole periods
            xp(F3_CTL, SUB_PER, 32'd40, 32'd0);
            t0 = now - 32'd5;
            k = edges0.size();
            xp(F3_ARM, 0, t0, 32'd0);
            wait (now == t0 + 32'd100);
            @(negedge clk);
            chk(edges0.size() == k + 3, $sformatf("late start: channel 0 fired %0d times (want 3)", edges0.size() - k));
            chk(edges0.size() == k + 3 && edges0[k] != t0, "the first firing is late (the deadline had passed)");
            chk(edges0.size() == k + 3 && edges0[k+1] == t0 + 40 && edges0[k+2] == t0 + 80,
                "the next ones land on the deadline + 40 and + 80, not on the late firing + 40");
            chk(late == 1'b1, "LATE records the late firing");
            // (the trace, and so the picture, ends here)
            if (tf != 0) begin $fclose(tf); tf = 0; end
            // a TPER write replaces the whole period: all ones, then 0,
            // leaves a one-shot channel (written while both are disarmed)
            xp(F3_CTL, SUB_PER, 32'd0, 32'd0);
            xp(F3_CTL, SUB_PER, 32'd0, 32'd1);
            k = 0;
            while (arm != 2'b00 && k < 2000) begin @(negedge clk); k = k + 1; end
            chk(arm == 2'b00, "TPER 0 on both channels: both disarm after their next firing");
            xp(F3_CTL, SUB_PER, 32'hFFFF_FFFF, 32'd0);
            xp(F3_CTL, SUB_PER, 32'hFFFF_FFFF, 32'd1);
            xp(F3_CTL, SUB_PER, 32'd0, 32'd0);
            xp(F3_CTL, SUB_PER, 32'd0, 32'd1);
            t0 = now + 32'd30;
            k = edges0.size();
            k1 = edges1.size();
            xp(F3_ARM, 0, t0, 32'd0);
            xp(F3_ARM, 0, t0 + 32'd10, 32'd1);
            wait (now == t0 + 32'd60);
            @(negedge clk);
            chk(edges0.size() == k + 1 && edges1.size() == k1 + 1 && arm == 2'b00,
                "a period of all ones overwritten by 0: each channel fires once and disarms");
        end else begin
            chk(edges0.size() == 1 && edges0[0] == t0, $sformatf("tile: channel 0 fires once, at T (%0d firings, first at T+%0d)", edges0.size(), edges0.size() ? edges0[0] - t0 : 32'd0));
            chk(edges1.size() == 1 && edges1[0] == t0 + 20, "tile: channel 1 fires once, at T+20");
            chk(arm == 2'b00, "tile: both channels disarm after firing");
        end
        if (tf != 0) $fclose(tf);
        if (errors == 0) $display("PERIOD BENCH (periodic = %0d) PASSED", PER);
        else $display("PERIOD BENCH: %0d checks FAILED", errors);
        $finish;
    end
    initial begin #200_000 $display("FAIL timeout"); $finish; end
endmodule
