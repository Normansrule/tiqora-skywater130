// tb_pins_qualify.sv - the board qualification program on the Basys 3
// netlist (Yosys synth_xilinx, the same script as the bitstream), board pins
// only, driven the way fpga/basys3/qualify.py drives a real board: wait for
// "QUAL ready", 't', 'q' (the transcript must equal +EXPECT=, which
// qualify.py --expect writes), two 't' readings a known time apart, and an
// unknown byte. Nothing inside the chip is probed.
`timescale 1ns/1ps
module tb_pins_qualify;
    reg clk = 0, btnC = 0, btnL = 0, btnR = 0, btnU = 0, RsRx = 1;
    reg [15:0] sw = 16'h0000;
    wire [15:0] led; wire [6:0] seg; wire dp; wire [3:0] an; wire RsTx; wire [7:0] JA;
    always #5 clk = ~clk;                                    // 100 MHz board oscillator
    basys3_top dut (.clk(clk), .btnC(btnC), .btnL(btnL), .btnR(btnR), .btnU(btnU), .sw(sw),
                    .led(led), .seg(seg), .dp(dp), .an(an), .RsRx(RsRx), .RsTx(RsTx), .JA(JA));

    localparam integer DIV = 8;                              // UART clocks per bit at 50 MHz (BAUD_DIV=8)
    localparam integer BIT_NS = DIV * 20;
    string got = "", want = "", path; integer fails = 0, checks = 0, trig0 = 0;
    initial begin : load
        integer fd, c; reg [7:0] cb;
        if (!$value$plusargs("EXPECT=%s", path)) path = "qual_expect.txt";
        fd = $fopen(path, "r");
        if (fd == 0) $fatal(1, "cannot open %s", path);
        c = $fgetc(fd);
        while (c != -1) begin cb = c[7:0]; want = {want, string'(cb)}; c = $fgetc(fd); end
        $fclose(fd);
    end

    // UART receiver on the RsTx pin, timed in nanoseconds from the start-bit edge
    initial begin : rx
        reg [7:0] b; integer i;
        #2000;
        forever begin
            @(negedge RsTx);
            #(BIT_NS + BIT_NS / 2);
            for (i = 0; i < 8; i = i + 1) begin b[i] = RsTx; #(BIT_NS); end
            got = {got, string'(b)};
        end
    end
    // TRIG0 rising edges, sampled on the bench's own 50 MHz clock: a zero-delay
    // gate netlist can glitch a pin within one time step, which is not a pulse
    reg c50 = 1'b0, led0_q = 1'b0;
    always @(posedge clk) c50 <= ~c50;
    always @(posedge c50) begin
        if (led[15] === 1'b1 && led[0] === 1'b1 && led0_q === 1'b0) trig0 = trig0 + 1;
        led0_q <= led[0];
    end

    task send(input [7:0] b);
        integer i;
        begin RsRx = 0; #(BIT_NS);
              for (i = 0; i < 8; i = i + 1) begin RsRx = b[i]; #(BIT_NS); end
              RsRx = 1; #(BIT_NS); end
    endtask
    function automatic bit has(input string s);
        for (int i = 0; i + s.len() <= got.len(); i++) if (got.substr(i, i + s.len() - 1) == s) return 1;
        return 0;
    endfunction
    task wait_for(input string s, input integer max_us);
        integer n; begin n = 0; while (!has(s) && n < max_us) begin #1000; n = n + 1; end end
    endtask
    function automatic integer tval;                         // the number in "t <n>\n"
        string n; n = got.substr(2, got.len() - 1);
        return n.atoi();                                     // atoi stops at the newline
    endfunction
    task chk(input bit ok, input string what);
        begin checks = checks + 1; if (!ok) fails = fails + 1;
              $display("  %s  %s", ok ? "ok  " : "FAIL", what); end
    endtask

    initial begin : main
        integer ta, tb; realtime ha, hb;
        wait_for("QUAL ready\n", 20000);
        chk(has("QUAL ready\n"), "the program announces itself on the USB serial pin");
        got = ""; send("t"); wait_for("\n", 2000);
        chk(got.len() > 2 && got.substr(0, 1) == "t ", "'t' answers with the timebase");
        trig0 = 0;
        got = ""; send("q"); wait_for("done\n", 60000);
        $display("  terminal: %s", got);
        chk(got == want, {"every character of the 'q' transcript matches ", path});
        $display("  LED 0 (TRIG0) rising edges during q: %0d", trig0);
        chk(trig0 == 5, "LED 0 (TRIG0) pulsed exactly five times for the train");
        // two 't' readings, timed by this bench's clock as qualify.py times them by the PC's
        got = ""; ha = $realtime; send("t"); wait_for("\n", 2000); ta = tval();
        #(4_000_000 - ($realtime - ha));
        got = ""; hb = $realtime; send("t"); wait_for("\n", 2000); tb = tval();
        $display("  t readings %0d and %0d: %0d ticks over %0.0f ns", ta, tb, tb - ta, hb - ha);
        chk((tb - ta) * 20 > (hb - ha) - 20000 && (tb - ta) * 20 < (hb - ha) + 20000,
            "the timebase runs at 50 MHz from the 100 MHz oscillator (within one polling loop)");
        got = ""; send("x"); wait_for("\n", 2000);
        chk(got == "? 78\n", "an unknown command byte is answered with its hex");
        // 'c': BTNL (ui_in[4]) held 60 us, timed by this bench; the events come back
        // stamped 3000 ticks apart (one tick either way: the press is not clock-aligned)
        begin : cap
            integer cr, cf; string num;
            cr = -1; cf = -1;
            got = ""; send("c"); wait_for("c ready\n", 2000);
            chk(got == "c ready\n", "'c' arms capture on BTNL (ui_in[4]) and answers c ready");
            #20000 btnL = 1; #60000 btnL = 0;
            got = ""; wait_for("c done 2\n", 8000);
            for (int i = 0; i + 6 <= got.len(); i++) begin
                if (got.substr(i, i + 5) == "cap R ") begin num = got.substr(i + 6, got.len() - 1); cr = num.atoi(); end
                if (got.substr(i, i + 5) == "cap F ") begin num = got.substr(i + 6, got.len() - 1); cf = num.atoi(); end
            end
            #20000;
            $display("  capture: %s", got);
            chk(has("c done 2\n") && cr >= 0 && cf >= 0 && !has("cap ?"), "a rising and a falling event on channel 4, and nothing else");
            chk(cf - cr >= 2999 && cf - cr <= 3001, "the events are stamped the 60 us BTNL was held apart, to one tick");
        end
        chk(led[6] === 1'b0, "no illegal instruction (LED 6 = ILLEGAL)");
        $display("%0d checks, %0d failures", checks, fails);
        if (fails == 0) $display("BASYS 3 NETLIST QUALIFY TEST PASSED"); else $display("BASYS 3 NETLIST QUALIFY TEST FAILED");
        if (fails != 0) $fatal(1, "netlist qualify test failed");
        $finish;
    end
endmodule
