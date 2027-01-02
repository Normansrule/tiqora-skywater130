// tb_filter.sv — the capture glitch filter is on in the general builds and
// off in the Tiny Tapeout tile, and the GPIO input path is unfiltered in both.
//
// Built three times (make filter): the tile (no define), TIQORA_MODES and
// TIQORA_PERIPH_PLUS. Capture channel 0 is enabled directly (the bench forces
// the unit's channel-enable register, no program needed) and ui_in[0] gets a
// 1-clock, a 2-clock and a 3-clock high pulse:
//   tile (FILTW = 0):    every pulse makes a capture event
//   general (FILTW = 2): only the 3-clock pulse does (3 equal samples)
// In every build the GPIO input sees the pin two clocks after it changes.
`timescale 1ns/1ps
`default_nettype none
module tb_filter;
`ifdef TIQORA_MODES
    localparam int WANT_FILTW = 2;
`elsif TIQORA_PERIPH_PLUS
    localparam int WANT_FILTW = 2;
`else
    localparam int WANT_FILTW = 0;
`endif
    reg clk = 0, rst_n = 0;
    reg [7:0] ui_in = 8'h08;
    wire [7:0] uo_out, uio_out, uio_oe;
    integer errors = 0, evts = 0;
    always #5 clk = ~clk;

    tt_um_normansrule_tiqora dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(8'h00),
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

    always @(posedge clk) if (rst_n && dut.u_soc.u_sync.evt[0]) evts = evts + 1;

    task automatic chk(input logic cond, input string msg);
        if (cond) $display("  ok    %s", msg);
        else begin $display("  FAIL  %s", msg); errors = errors + 1; end
    endtask

    // trace state (see +TRACE below); declared before hi_for, which sets it:
    // Icarus 13, used by Tiny Tapeout's gl_test, rejects use before declaration
    integer tf = 0, pulse_id = 0, tcyc = 0;

    task automatic hi_for(input integer n, input logic want);
        integer evts0;
        evts0 = evts;
        @(negedge clk); pulse_id = n; tcyc = 0;
        @(negedge clk) ui_in[0] = 1'b1;
        repeat (n) @(negedge clk);
        ui_in[0] = 1'b0;
        repeat (10) @(negedge clk);
        pulse_id = 0;
        repeat (2) @(negedge clk);
        chk((evts != evts0) == want,
            $sformatf("a %0d-clock pulse %s a capture event", n, want ? "makes" : "does not make"));
    endtask

    // +TRACE=file: one line per clock while a test pulse is on its way, with
    // the pin, the synchronizer output, the filtered level and the capture
    // event (docs/tools/filter_wave.py draws docs/images/filter_wave.svg)
    string tname;
    initial if ($value$plusargs("TRACE=%s", tname)) tf = $fopen(tname, "w");
    always @(posedge clk) if (tf != 0 && pulse_id != 0) begin
        #1 $fdisplay(tf, "pulse %0d clock %0d pin %0b sync %0b level %0b event %0b",
            pulse_id, tcyc, ui_in[0], dut.u_soc.u_sync.u_cap.sync1[0],
            dut.u_soc.u_sync.u_cap.stable[0], dut.u_soc.u_sync.evt[0]);
        tcyc = tcyc + 1;
    end
    integer k, lat;
    initial begin
        repeat (4) @(negedge clk);
        rst_n = 1;
        force dut.u_soc.u_sync.cfg_en = 8'h01;
        force dut.u_soc.u_sync.cfg_fall = 8'h00;
        force dut.u_soc.u_sync.cfg_both = 1'b0;
        repeat (4) @(negedge clk);
        chk(dut.u_soc.FILTW == WANT_FILTW, $sformatf("the build's filter length is %0d", WANT_FILTW));
        hi_for(1, WANT_FILTW == 0);
        hi_for(2, WANT_FILTW == 0);
        hi_for(3, 1'b1);
        // GPIO input latency: two clocks from the pin, filter or not
        @(negedge clk) ui_in[1] = 1'b1;
        lat = -1;
        for (k = 1; k <= 8 && lat < 0; k++) begin
            @(posedge clk); #1;
            if (dut.u_soc.pin_sync[1] === 1'b1) lat = k;
        end
        chk(lat == 2, $sformatf("GPIO input follows the pin after %0d clocks (want 2)", lat));
        if (errors == 0) $display("FILTER BENCH (FILTW = %0d) PASSED", WANT_FILTW);
        else             $display("FILTER BENCH FAILED: %0d", errors);
        if (tf != 0) $fclose(tf);
        $finish;
    end
endmodule
