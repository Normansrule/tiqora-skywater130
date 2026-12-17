// tb_demoboard.sv — the silicon bring-up ladder, at the pins, in simulation.
//
// sw/demoboard/tpboot.py bringup() runs this ladder on a Tiny Tapeout demo
// board, with the demo board's microcontroller as the only instrument. This
// bench walks the same rungs against the RTL, from the pins only, so every
// rung is known to pass on a correct chip before anyone holds one:
//
//   1 pins     clocked and held in reset with the boot strap high: UART TX
//              idles high, HALT and ILLEGAL low
//   2 bootrom  "TP>" arrives on uo_out[4] (the chip -> host direction)
//   3 load     the qualification program (sw/examples/basys3_qualify.c,
//              linked for RAM: sw/link_ram.ld) goes in on ui_in[3] and the
//              boot ROM answers its byte sum and 'K' (host -> chip, RAM writes)
//   4 program  it prints "QUAL ready"; 'q' gets the fixed transcript, which
//              must equal fpga/basys3/qualify.py --expect character for
//              character (+EXPECT=); TRIG0 (uo_out[0]) pulses exactly 5 times
//   (not here: the board's "clock" rung, which times HEARTBEAT, uo_out[7] =
//   t_now[23] in src/tp_soc.sv, over 2^23 clocks per edge; the timebase rung
//   below checks the same counter through the chip's own readings)
//   5 timebase two 't' readings DT clocks apart differ by DT (within one
//              polling loop): the timebase counts the clock the board supplies
//   6 capture  'c' arms capture channel 4 on both edges; the bench holds
//              ui_in[4] high for HOLD clocks; the chip reports a rising and a
//              falling event stamped exactly HOLD ticks apart
//
// The demo board runs the chip at 4.17 MHz so the reset divider (434) gives
// 9600 baud; here both the boot ROM and the program use DIV clocks per bit
// (the boot ROM by defparam, the program by -DBAUD_DIV), which keeps the rule
// the board depends on: the program never changes the divider the ROM uses.
// Read latency 0 (ui_in[2:0]): the memory models here have no pad delay.
`default_nettype none
`timescale 1ns/1ps

module tb_demoboard;
    localparam int DIV = 64;
    localparam int DT  = 200000;            // clocks between the two 't' requests (about)
    localparam int HOLD = 5000;             // clocks the capture pin is held high
    reg        clk = 1'b0, rst_n = 1'b0, ena = 1'b1;
    reg  [7:0] ui_in = 8'h88;               // ui[7] boot strap, ui[3] RX idle high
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
    defparam dut.u_soc.u_periph.DIV_RESET = DIV;

    qspi_flash_model #(.DUMMY(4), .WORDS(64)) u_flash (
        .cs_n(cs_f), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(flash_sd));
    qspi_psram_model #(.DUMMY(6), .BYTES(65536)) u_psram (
        .cs_n(cs_r), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(psram_sd));

    task chk(input cond, input [8*120:1] msg);
        begin
            checks = checks + 1;
            if (cond) $display("  ok    %0s", msg);
            else begin errors = errors + 1; $display("  FAIL  %0s", msg); end
        end
    endtask

    // ---- the demo board's bit-banged UART, in clocks ----
    task host_send(input [7:0] b);
        integer i;
        begin
            ui_in[3] = 1'b0; repeat (DIV) @(posedge clk);
            for (i = 0; i < 8; i = i + 1) begin ui_in[3] = b[i]; repeat (DIV) @(posedge clk); end
            ui_in[3] = 1'b1; repeat (DIV) @(posedge clk);
        end
    endtask

    // one byte, or 8'hFF with timed_out set if no start bit within `limit` clocks
    reg timed_out;
    task host_recv(input integer limit, output [7:0] b);
        integer i, t;
        begin
            t = 0; timed_out = 1'b0; b = 8'hFF;
            while (uo_out[4] !== 1'b0 && !timed_out) begin
                @(posedge clk); t = t + 1;
                if (t > limit) timed_out = 1'b1;
            end
            if (!timed_out) begin
                repeat (DIV / 2) @(posedge clk);
                for (i = 0; i < 8; i = i + 1) begin repeat (DIV) @(posedge clk); b[i] = uo_out[4]; end
                repeat (DIV) @(posedge clk);
            end
        end
    endtask

    // one line, up to and including '\n'
    task recv_line(output string s);
        reg [7:0] c;
        reg [7:0] tmp;
        begin
            s = "";
            c = 8'h00;
            while (c != 8'h0A) begin
                host_recv(400_000, c);   // ten times the longest gap a working program leaves (QUAL ready, every 40,000 clocks)
                if (timed_out) begin s = {s, "<timeout>"}; c = 8'h0A; end
                else begin tmp = c; s = {s, string'(tmp)}; end
                // a wrong baud rate gives bytes but never a newline: stop at a long line
                if (c != 8'h0A && s.len() >= 120) begin s = {s, "<no newline>"}; c = 8'h0A; end
            end
        end
    endtask

    // TRIG0 pulses, counted on the clock the way a logic analyser samples
    longint cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;
    integer trig0 = 0;
    reg     trig0_q = 1'b0;
    always @(posedge clk) begin
        trig0_q <= uo_out[0];
        if (rst_n && uo_out[0] && !trig0_q) trig0 = trig0 + 1;
    end
    reg ever_illegal = 1'b0;
    always @(posedge clk) if (rst_n && uo_out[6]) ever_illegal = 1'b1;

    // the program image, from qualify_ram.hex (one little-endian word per line)
    reg  [31:0] image [0:4095];
    integer     nwords;
    task send_image(output integer s);
        integer j, m;
        reg [31:0] s1, s2, chkw;
        reg [7:0]  bt;
        begin
            for (m = 0; m < 4; m = m + 1) host_send((4 * nwords) >> (8 * m));
            s = 0; s1 = 0; s2 = 0;
            for (j = 0; j < nwords; j = j + 1)
                for (m = 0; m < 4; m = m + 1) begin
                    bt = image[j] >> (8 * m);
                    host_send(bt);
                    s = s + bt; s1 = s1 + bt; s2 = s2 + s1;
                end
            chkw = {s2[15:0], s1[15:0]};
            for (m = 0; m < 4; m = m + 1) host_send(chkw >> (8 * m));
        end
    endtask

    // the decimal number after "t " in a line
    function automatic longint tval(input string s);
        longint v; integer i; reg [7:0] c;
        v = 0;
        for (i = 2; i < s.len(); i = i + 1) begin
            c = s[i];
            if (c >= 8'd48 && c <= 8'd57) v = v * 10 + (c - 8'd48);
        end
        return v;
    endfunction

    string want, got, line, expect_file, t1, t2, l1, l2, l3;
    integer fd, k, sum, rc;
    reg [7:0] b, got_sum, got_k;
    reg [8*16:1] banner;
    longint dt, c1, c2, rv, fv;

    initial begin
        if (!$value$plusargs("EXPECT=%s", expect_file)) expect_file = "qual_expect.txt";
        want = "";
        fd = $fopen(expect_file, "r");
        if (fd == 0) begin $display("  FAIL  cannot open %0s", expect_file); $finish; end
        rc = $fgetc(fd);
        while (rc >= 0) begin
            b = rc[7:0];
            want = {want, string'(b)};
            rc = $fgetc(fd);
        end
        $fclose(fd);
        for (k = 0; k < 4096; k = k + 1) image[k] = 32'hxxxx_xxxx;
        $readmemh("qualify_ram.hex", image);
        nwords = 0;
        while (nwords < 4096 && image[nwords] !== 32'hxxxx_xxxx) nwords = nwords + 1;

        $display("\n=== Silicon bring-up ladder (sw/demoboard/tpboot.py bringup), at the pins ===");
        $display("  program: basys3_qualify.c linked for RAM, %0d bytes; %0d clocks per bit", 4 * nwords, DIV);
        repeat (20) @(posedge clk);

        // 1 pins (sampled while clocked and held in reset, as tpboot.py samples them)
        chk(uo_out[4] === 1'b1 && uo_out[5] === 1'b0 && uo_out[6] === 1'b0,
            "1 pins: clocked and held in reset, TX idles high, HALT and ILLEGAL are low");
        rst_n = 1'b1;

        // 2 bootrom
        banner = 0;
        for (k = 0; k < 3; k = k + 1) begin host_recv(200000, b); banner = {banner[8*15:1], b}; end
        chk(banner[24:1] == "TP>", "2 bootrom: the boot ROM announces TP>");

        // 3 load
        send_image(sum);
        host_recv(200000, got_sum);
        host_recv(200000, got_k);
        chk(got_sum == sum[7:0] && got_k == "K", "3 load: the program goes in; byte sum and K come back");

        // 4 program
        recv_line(line);
        chk(line == "QUAL ready\n", "4 program: it starts from RAM and announces QUAL ready");
        repeat (2 * DIV) @(posedge clk);
        // drain any further announcements that started before 'q'
        trig0 = 0;
        host_send("q");
        got = "";
        recv_line(line);
        k = 0;
        while (line == "QUAL ready\n" && k < 8) begin recv_line(line); k = k + 1; end
        got = line;
        // a silent chip ends the transcript at its first timeout, not 4M clocks per missing line
        while (line != "done\n" && line.len() < 40 && got.len() < 400 && !timed_out) begin recv_line(line); got = {got, line}; end
        chk(got == want, "4 program: the 'q' transcript equals qualify.py --expect, character for character");
        if (got != want) $display("        got:\n%0s", got);
        chk(trig0 == 5, "4 program: TRIG0 pulsed exactly 5 times at the pin");
        if (trig0 != 5) $display("        TRIG0 pulses: %0d", trig0);

        // 5 timebase
        host_send("t"); c1 = cyc; recv_line(t1);
        repeat (DT) @(posedge clk);
        host_send("t"); c2 = cyc; recv_line(t2);
        dt = tval(t2) - tval(t1);
        chk(t1.substr(0, 1) == "t " && dt >= (c2 - c1) - 200 && dt <= (c2 - c1) + 200,
            "5 timebase: two 't' readings differ by the clocks between them (+/- one polling loop)");
        $display("        't' readings %0d clocks apart: %0d ticks", c2 - c1, dt);
        // 6 capture (the chip prints nothing while the pin is driven: the events wait in its queue)
        host_send("c"); recv_line(line);
        chk(line == "c ready\n", "6 capture: 'c' arms capture channel 4 and answers c ready");
        repeat (1000) @(posedge clk);
        @(posedge clk); #1 ui_in[4] = 1'b1; c1 = cyc;
        repeat (HOLD) @(posedge clk);
        #1 ui_in[4] = 1'b0; c2 = cyc;
        recv_line(l1); recv_line(l2); recv_line(l3);
        rv = tval(l1); fv = tval(l2);
        chk(l1.substr(0, 5) == "cap R " && l2.substr(0, 5) == "cap F " && l3 == "c done 2\n",
            "6 capture: a rising then a falling event on channel 4, and nothing else");
        chk(fv - rv == c2 - c1, "6 capture: the two timestamps are exactly the clocks the pin was held apart");
        $display("        held %0d clocks: events stamped %0d and %0d ticks after c ready", c2 - c1, rv, fv);
        chk(!ever_illegal, "ILLEGAL never rose on the whole ladder");

        $display("\n%0d checks, %0d failures", checks, errors);
        if (errors == 0) $display("BRINGUP LADDER PASSED\n");
        else             $display("BRINGUP LADDER FAILED\n");
        $finish;
    end
endmodule
