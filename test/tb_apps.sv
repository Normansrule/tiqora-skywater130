// tb_apps.sv — sw/tp_apps.h end to end, at the pins (make apps).
//
// sw/examples/apps_demo.c runs from flash. The bench is the host on the
// serial line and the signal source and logic analyser on the pins:
//   wave     a square wave the bench draws on ui_in[5] (period 1000 ticks,
//            300 high): the chip's period, high time and spread must be
//            those exact tick counts
//   train    16 pulses on TRIG0: every rising edge on the tick the chip
//            names plus k * period, every pulse exactly `high` ticks wide,
//            and the chip says all were on time
//   min      the same at TP_TRAIN_MIN_PERIOD (sw/tp_apps.h, passed in as
//            TRAIN_MIN): the documented minimum really holds
//   short    at half that period the chip must report a late edge
//   edge     a wave TP_WAVE_MIN_HALF (WAVE_HALF) ticks high and low: the
//            documented limit really holds
//   fast     a 60-tick wave overruns the two-event queue: the chip must
//            report a lost edge, not a wrong frequency
`default_nettype none
`timescale 1ns/1ps

`ifndef TRAIN_MIN
`define TRAIN_MIN 400
`endif
`ifndef WAVE_HALF
`define WAVE_HALF 400
`endif

module tb_apps;
    localparam int BOOT_DIV = 32;
    localparam int PROG_DIV = 8;        // BAUD_DIV=8 build
    localparam int MINP     = `TRAIN_MIN;
    localparam int HALF     = `WAVE_HALF;
    reg        clk = 1'b0, rst_n = 1'b0, ena = 1'b1;
    reg  [7:0] ui_in = 8'h08;           // UART RX idle high
    wire [7:0] uo_out, uio_out, uio_oe;
    integer errors = 0, checks = 0;
    always #5 clk = ~clk;

    wire sck  = uio_out[3];
    wire cs_f = uio_out[0];
    wire cs_r = uio_out[6];
    wire [3:0] flash_sd, psram_sd;
    wire [3:0] sd_bus = uio_oe[1] ? {uio_out[5], uio_out[4], uio_out[2], uio_out[1]}
                      : (!cs_f ? flash_sd : (!cs_r ? psram_sd : 4'hF));
    wire [7:0] uio_in = {2'b00, sd_bus[3], sd_bus[2], 1'b0, sd_bus[1], sd_bus[0], 1'b0};

    tt_um_normansrule_tiqora dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in),
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));

    defparam dut.u_soc.u_periph.DIV_RESET = BOOT_DIV;
    qspi_flash_model #(.DUMMY(4), .WORDS(4096)) u_flash (
        .cs_n(cs_f), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(flash_sd));
    qspi_psram_model #(.DUMMY(6), .BYTES(1 << 20)) u_psram (
        .cs_n(cs_r), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(psram_sd));

    task chk(input cond, input [8*72:1] msg);
        begin
            checks = checks + 1;
            if (cond) $display("  ok    %0s", msg);
            else begin errors = errors + 1; $display("  FAIL  %0s", msg); end
        end
    endtask

    wire [31:0] now = dut.u_soc.u_sync.now;
    integer     cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    // ---- the host end of the serial line (as tb_mcu.sv) ----
    reg [7:0] rx_buf [0:1023];
    integer   rx_n = 0;
    always begin : receiver
        integer i; reg [7:0] b;
        @(posedge clk);
        if (rst_n && uo_out[4] === 1'b0) begin
            repeat (PROG_DIV / 2) @(posedge clk);
            for (i = 0; i < 8; i = i + 1) begin repeat (PROG_DIV) @(posedge clk); b[i] = uo_out[4]; end
            repeat (PROG_DIV) @(posedge clk);
            if (rx_n < 1024) rx_buf[rx_n] = b;
            rx_n = rx_n + 1;
        end
    end

    task host_send(input [7:0] b);
        integer i;
        begin
            ui_in[3] = 1'b0; repeat (PROG_DIV) @(posedge clk);
            for (i = 0; i < 8; i = i + 1) begin ui_in[3] = b[i]; repeat (PROG_DIV) @(posedge clk); end
            ui_in[3] = 1'b1; repeat (PROG_DIV) @(posedge clk);
        end
    endtask

    integer   rd = 0;
    reg [7:0] line [0:79];
    integer   len;
    task get_line(output logic got);
        integer t;
        begin
            len = 0; got = 1'b0; t = 0;
            while (!got && t < 2000000) begin
                if (rd < rx_n) begin
                    if (rx_buf[rd] == 8'h0a) got = 1'b1;
                    else if (len < 80) begin line[len] = rx_buf[rd]; len = len + 1; end
                    rd = rd + 1;
                end else begin @(posedge clk); t = t + 1; end
            end
            $write("        chip: \"");
            for (t = 0; t < len; t = t + 1) $write("%c", line[t]);
            $display("\"%0s", got ? "" : "  (timed out)");
        end
    endtask

    function automatic logic starts(input [8*8:1] s, input integer n);
        integer i;
        begin
            starts = (len >= n);
            for (i = 0; i < n && i < len; i = i + 1)
                if (line[i] !== s[8*(n - i) -: 8]) starts = 1'b0;
        end
    endfunction

    // Decimal (optionally negative) number at line[p]; p moves past it and one space.
    integer p;
    task num(output integer v);
        logic neg;
        begin
            v = 0; neg = 1'b0;
            if (p < len && line[p] == "-") begin neg = 1'b1; p = p + 1; end
            while (p < len && line[p] >= "0" && line[p] <= "9") begin
                v = v * 10 + (line[p] - "0"); p = p + 1;
            end
            if (neg) v = -v;
            p = p + 1;
        end
    endtask

    // ---- the signal source on ui_in[5] ----
    integer wave_per = 0, wave_high = 0;     // 0 = off
    always begin : source
        integer k;
        @(negedge clk);
        if (wave_per != 0) begin
            ui_in[5] = 1'b1;
            for (k = 0; k < wave_high && wave_per != 0; k = k + 1) @(negedge clk);
            ui_in[5] = 1'b0;
            for (k = wave_high; k < wave_per - 1 && wave_per != 0; k = k + 1) @(negedge clk);
        end
    end

    // ---- the logic analyser on TRIG0 ----
    reg  [31:0] rise [0:63];
    integer     width [0:63];
    integer     n_rise = 0;
    reg         trig_q = 1'b0;
    always @(posedge clk) if (rst_n) begin
        trig_q <= uo_out[0];
        if (uo_out[0] && !trig_q) begin
            if (n_rise < 64) begin rise[n_rise] = now; width[n_rise] = 0; end
            n_rise = n_rise + 1;
        end
        if (uo_out[0] && n_rise > 0 && n_rise <= 64) width[n_rise - 1] = width[n_rise - 1] + 1;
    end

    // Check the last train: 16 edges from `first`, start + k * per, `high` wide.
    task check_train(input integer first, input integer start, input integer per,
                     input integer high, input [8*24:1] what);
        integer k, bad_t, bad_w;
        begin
            bad_t = 0; bad_w = 0;
            for (k = 0; k < 16; k = k + 1) begin
                if (rise[first + k] !== start + k * per) bad_t = bad_t + 1;
                if (width[first + k] != high) bad_w = bad_w + 1;
            end
            $display("        %0s: rises at %0d, %0d, ..., %0d; %0d mistimed, %0d wrong width",
                     what, rise[first], rise[first + 1], rise[first + 15], bad_t, bad_w);
            chk(n_rise == first + 16, "exactly 16 pulses on TRIG0");
            chk(bad_t == 0, "every rising edge on start + k * period, to the tick");
            chk(bad_w == 0, "every pulse exactly the programmed width");
        end
    endtask

    logic   got;
    integer r, n, sum, high, mn, mx, s, ok, first;

    initial begin
        $dumpfile("tb_apps.vcd");
        $dumpvars(1, tb_apps);
        #1 $readmemh("apps_flash.hex", u_flash.mem);
        $display("\n=== sw/tp_apps.h at the pins: apps_demo.c from flash (TP_TRAIN_MIN_PERIOD %0d) ===", MINP);
        repeat (10) @(posedge clk); rst_n = 1'b1;

        get_line(got);
        chk(got && starts("apps", 4), "boots from flash and prints apps");

        $display("[tp_measure_wave: 1000-tick period, 300 high, on pin 5]");
        host_send("w");
        repeat (3000) @(posedge clk);
        wave_high = 300; wave_per = 1000;
        get_line(got);
        wave_per = 0; ui_in[5] = 1'b0;
        p = 5; num(r); num(n); num(sum); num(high); num(mn); num(mx);
        chk(got && starts("wave", 4) && r == 0, "measurement succeeds (TP_WAVE_OK)");
        chk(n == 8, "8 periods measured");
        chk(sum == 8000, "total period 8 x 1000 ticks, exact");
        chk(high == 2400, "total high time 8 x 300 ticks: duty 30.0%");
        chk(mn == 1000 && mx == 1000, "shortest = longest = 1000: zero spread");

        $display("[tp_pulse_train: 16 pulses, period 600, 150 high]");
        first = n_rise;
        get_line(got);
        p = 6; num(s); num(ok);
        chk(got && starts("train", 5) && ok == 1, "the chip reports every edge on time");
        check_train(first, s, 600, 150, "train");

        $display("[tp_pulse_train at TP_TRAIN_MIN_PERIOD = %0d, 100 high]", MINP);
        first = n_rise;
        get_line(got);
        p = 4; num(s); num(ok);
        chk(got && starts("min", 3) && ok == 1, "on time at the documented minimum period");
        check_train(first, s, MINP, 100, "min");

        $display("[tp_pulse_train at half that period]");
        get_line(got);
        p = 6; num(ok);
        chk(got && starts("short", 5) && ok == 0, "too short a period is reported late (STAT LATE)");

        $display("[tp_measure_wave at TP_WAVE_MIN_HALF = %0d ticks high and low]", HALF);
        repeat (2000) @(posedge clk);
        host_send("m");
        repeat (3000) @(posedge clk);
        wave_high = HALF; wave_per = 2 * HALF;
        get_line(got);
        wave_per = 0; ui_in[5] = 1'b0;
        p = 5; num(r); num(n); num(sum); num(high); num(mn); num(mx);
        chk(got && starts("edge", 4) && r == 0, "keeps up at the documented minimum (TP_WAVE_OK)");
        chk(n == 8 && sum == 16 * HALF && high == 8 * HALF && mn == 2 * HALF && mx == 2 * HALF,
            "8 periods of exactly 2 x TP_WAVE_MIN_HALF, half of it high");

        $display("[tp_measure_wave on a wave too fast for the queue: 60-tick period]");
        repeat (2000) @(posedge clk);
        host_send("f");
        repeat (3000) @(posedge clk);
        wave_high = 30; wave_per = 60;
        get_line(got);
        wave_per = 0; ui_in[5] = 1'b0;
        p = 5; num(r);
        chk(got && starts("fast", 4) && r == -1, "reports a lost edge (TP_WAVE_LOST), not a wrong frequency");

        get_line(got);
        chk(got && starts("done", 4), "the program finished");
        p = 0;
        while (!dut.u_soc.g_cpu.u_core.halted && p < 100000) begin @(posedge clk); p = p + 1; end
        chk(dut.u_soc.g_cpu.u_core.halted === 1'b1 && dut.u_soc.g_cpu.u_core.illegal_q === 1'b0,
            "main() returned, the core halted, no illegal instruction");
        $display("        (%0d clocks)", cyc);

        $display("\n%0d checks, %0d failures", checks, errors);
        if (errors == 0) $display("APPS TEST PASSED\n");
        else             $display("APPS TEST FAILED\n");
        $finish;
    end

    initial begin
        #60_000_000;
        $display("  FAIL  timed out\nAPPS TEST FAILED");
        $finish;
    end
endmodule
