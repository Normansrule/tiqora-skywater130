// tb_periph.sv — the watchdog, the PWM channels and the SPI master
// (TIQORA_PERIPH_PLUS), at the pins.
//
// Runs sw/examples/periph_e2e.c from the QSPI flash model through the Tiny
// Tapeout top built with TIQORA_PERIPH_PLUS, and:
//   * checks the program's whole transcript on the UART, across the two
//     watchdog resets it provokes (a starved watchdog, then a wrong key);
//   * plays an SPI slave on the pins (SCK uo_out[2], MOSI uo_out[3], MISO
//     ui_in[6], chip select uo_out[6]) in whichever mode the master runs:
//     it answers 0x3C + n to the first byte of frame n and the complement of
//     that byte to the second, and checks it received the bytes the program
//     sent;
//   * writes a trace (+TRACE=file): every store to the peripheral registers,
//     every load from the new ones (0x24 up) and what it returned, every
//     change on ui_in and on uo_out, and the edges where the chip's internal
//     reset rose. sw/periph_model.py replays the stores and the inputs and
//     must predict every GPIO, PWM and SPI pin on every clock, every load
//     and the exact edge of each reset (make periph runs it);
//   * checks, from the pins, that each watchdog reset is a real one: every
//     output at its power-up value while it is held, and the chip boots
//     again from flash, not from the boot ROM, although BOOT (ui_in[7]) is
//     high and the latency straps (ui_in[2:0]) read 5 by then. A watchdog
//     reset keeps the straps the external reset latched.
//
// Run with:  make periph    (SEED=n picks the random PWM steps)
`default_nettype none
`timescale 1ns/1ps

module tb_periph;
    localparam int BOOT_DIV = 32;
    localparam int PROG_DIV = 8;        // what the program sets (BAUD_DIV=8 build)
    reg        clk = 1'b0, rst_n = 1'b0;
    reg  [7:0] ui_in = 8'h08;           // UART RX idle high, BOOT low, read latency 0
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
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

    defparam dut.u_soc.u_periph.DIV_RESET = BOOT_DIV;
    qspi_flash_model #(.DUMMY(4), .WORDS(16384)) u_flash (
        .cs_n(cs_f), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(flash_sd));
    qspi_psram_model #(.DUMMY(6), .BYTES(1 << 20)) u_psram (
        .cs_n(cs_r), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(psram_sd));

    task automatic chk(input logic cond, input string msg);
        begin
            checks = checks + 1;
            if (cond) $display("  ok    %0s", msg);
            else begin errors = errors + 1; $display("  FAIL  %0s", msg); end
        end
    endtask

    // ---- the trace for sw/periph_model.py (observation only) ----
    integer    tf, edge_n = 0;
    reg [7:0]  uo_last = 8'hxx, ui_last = 8'hxx;
    reg        rstc_q = 1'b0;
    wire       p_wr   = dut.u_soc.p_req && dut.u_soc.p_we;
    wire       p_rd   = dut.u_soc.p_req && !dut.u_soc.p_we && dut.u_soc.p_addr >= 4'd9;
    wire       rstc   = dut.u_soc.rst_core;
    always @(posedge clk) if (rst_n) begin
        if (uo_out !== uo_last) begin $fwrite(tf, "P %0d %02x\n", edge_n, uo_out); uo_last = uo_out; end
        if (ui_in !== ui_last) begin $fwrite(tf, "I %0d %02x\n", edge_n, ui_in); ui_last = ui_in; end
        if (p_wr) $fwrite(tf, "W %0d %02x %08x\n", edge_n, {dut.u_soc.p_addr, 2'b00}, dut.u_soc.p_wdata);
        if (p_rd) $fwrite(tf, "L %0d %02x %08x\n", edge_n, {dut.u_soc.p_addr, 2'b00}, dut.u_soc.p_rdata);
        if (rstc && !rstc_q) $fwrite(tf, "R %0d\n", edge_n);
        rstc_q = rstc;
        edge_n = edge_n + 1;
    end

    // ---- the host end of the serial line ----
    reg [7:0] rx_buf [0:1023];
    integer   rx_n = 0;
    always begin : receiver
        integer i; reg [7:0] b;
        @(posedge clk);
        if (rst_n && !rstc && uo_out[4] === 1'b0) begin
            repeat (PROG_DIV / 2) @(posedge clk);
            for (i = 0; i < 8; i = i + 1) begin repeat (PROG_DIV) @(posedge clk); b[i] = uo_out[4]; end
            repeat (PROG_DIV) @(posedge clk);
            if (rx_n < 1024) rx_buf[rx_n] = b;
            rx_n = rx_n + 1;
        end
    end

    integer   rd = 0;
    reg [7:0] line [0:79];
    integer   len;
    logic     got;
    task get_line(input integer limit);
        integer t;
        begin
            len = 0; got = 1'b0; t = 0;
            while (!got && t < limit) begin
                if (rd < rx_n) begin
                    if (rx_buf[rd] == 8'h0a) got = 1'b1;
                    else if (len < 80) begin line[len] = rx_buf[rd]; len = len + 1; end
                    rd = rd + 1;
                end else begin @(posedge clk); t = t + 1; end
            end
            $write("        chip: \"");
            for (t = 0; t < len; t = t + 1) $write("%c", line[t]);
            $display("\"%0s", got ? "" : "  (timed out)");
            if (!got) begin        // every later line would time out too: stop here
                $display("  FAIL  no line from the chip within %0d clocks\nPERIPH TEST FAILED", limit);
                $finish;
            end
        end
    endtask

    function automatic logic line_is(input string s);
        line_is = (len == s.len());
        for (int i = 0; i < s.len() && i < len; i++)
            if (line[i] !== s[i]) line_is = 1'b0;
    endfunction

    task automatic expect_line(input string s);
        get_line(200000);
        chk(got && line_is(s), {"the chip says \"", s, "\""});
    endtask

    // ---- each watchdog reset, watched at the pins ----
    integer bites = 0, held_clocks = 0, held_bad = 0, boot_fetch_bad = 0;
    always @(posedge clk) if (rst_n) begin
        if (rstc) begin
            held_clocks = held_clocks + 1;
            // one clock into the internal reset, every output is at its reset value
            if (rstc_q && !(uo_out === 8'h10 && cs_f === 1'b1 && cs_r === 1'b1)) held_bad = held_bad + 1;
        end
        if (rstc && !rstc_q) bites = bites + 1;
        // after a bite the core must fetch from flash, never the boot ROM
        if (bites > 0 && dut.u_soc.g_cpu.u_core.imem_req && dut.u_soc.g_cpu.u_core.imem_addr[31:28] == 4'h4)
            boot_fetch_bad = boot_fetch_bad + 1;
    end

    // ---- an SPI slave on the pins, in the master's mode ----
    // The mode is read from the master's own register when the chip select
    // falls. A leading edge takes SCK away from its idle level (CPOL); with
    // CPHA 0 the slave samples MOSI on leading edges and shifts on trailing
    // ones (bit 7 out when selected), with CPHA 1 the other way round. Its
    // output changes 1 ns after its shift edge. Frame n answers 0x3C + n,
    // then the complement of the first byte it received.
    localparam int SPI_FRAMES = 6;
    wire       s_sck = uo_out[2], s_mosi = uo_out[3], s_cs = uo_out[6];
    reg        s_cpol = 1'b0, s_cpha = 1'b0, s_cs_q = 1'b1, s_sel = 1'b0;
    reg  [7:0] s_out = 8'h00, s_in = 8'h00;
    reg  [7:0] s_got [0:2*SPI_FRAMES-1];
    integer    s_frame = 0, s_byte = 0, s_bit = 0;
    always @(posedge clk) begin
        if (rst_n && !rstc && s_frame < SPI_FRAMES && s_cs === 1'b0 && s_cs_q === 1'b1
            && dut.u_soc.u_periph.u_spi.en === 1'b1) begin
            s_cpol = dut.u_soc.u_periph.u_spi.cpol;
            s_cpha = dut.u_soc.u_periph.u_spi.cpha;
            s_out = 8'h3C + s_frame[7:0]; s_bit = 0; s_byte = 0; s_sel = 1'b1;
            if (!s_cpha) ui_in[6] <= #1 s_out[7];
        end
        if (s_sel && s_cs !== 1'b0) begin s_sel = 1'b0; s_frame = s_frame + 1; end
        s_cs_q = s_cs;
    end
    always @(s_sck) if (s_sel && (s_sck === 1'b0 || s_sck === 1'b1)) begin
        if ((s_sck !== s_cpol) ^ s_cpha) begin          // sample edge
            s_in = {s_in[6:0], s_mosi};
            s_bit = s_bit + 1;
            if (s_bit == 8) begin
                if (s_byte < 2) s_got[2*s_frame + s_byte] = s_in;
                if (s_byte == 0) s_out = ~s_in;
                s_byte = s_byte + 1; s_bit = 0;
            end
        end else                                        // shift edge
            ui_in[6] <= #1 s_out[7 - s_bit];
    end

    function automatic [7:0] spi_b1(input integer k); spi_b1 = 8'h5A + 8'h13 * k[7:0]; endfunction
    function automatic [7:0] spi_b2(input integer k); spi_b2 = 8'hA5 ^ (8'h21 * k[7:0]); endfunction
    function automatic logic [3:0] hexval(input [7:0] c);
        hexval = (c >= "a") ? 4'(c - "a" + 10) : 4'(c - "0");
    endfunction

    string trace;
    initial begin
        if (!$value$plusargs("TRACE=%s", trace)) trace = "periph_trace.txt";
        tf = $fopen(trace, "w");
        #1 $readmemh("periph_flash.hex", u_flash.mem);
        $display("\n=== Tiqora: watchdog, PWM and SPI (TIQORA_PERIPH_PLUS), periph_e2e.c from flash ===");
        repeat (8) @(posedge clk);
        @(negedge clk) rst_n = 1'b1;

        $display("[boot 1: PWM, then a watchdog kicked in time, then starved]");
        expect_line("ready 000000f0");
        expect_line("pwm");
        get_line(400000);
        chk(got && line_is("rb Y"), "PWM registers read back what was written");
        expect_line("rand");
        get_line(2000000);
        chk(got && line_is("spi"), "the random PWM steps ran to the end");
        for (int k = 0; k < SPI_FRAMES; k++) begin : spi_frames
            logic [15:0] v;
            get_line(400000);
            v = {hexval(line[6]), hexval(line[7]), hexval(line[8]), hexval(line[9])};
            if (k < SPI_FRAMES - 1)
                chk(got && len == 10 && line[0] == "x" && v == {8'h3C + k[7:0], ~spi_b1(k)},
                    $sformatf("SPI frame %0d (mode %0d): the master read the slave's %02x %02x",
                              k, k < 4 ? k : 3, 8'h3C + k[7:0], ~spi_b1(k)));
            else
                chk(got && len == 10 && line[0] == "x", "SPI frame 5 (25 MHz) ran; its read is checked by the model");
            chk(s_got[2*k] === spi_b1(k) && s_got[2*k+1] === spi_b2(k),
                $sformatf("SPI frame %0d: the slave received %02x %02x", k, s_got[2*k], s_got[2*k+1]));
        end
        expect_line("slock Y");
        get_line(200000);
        chk(got && line_is("spi done"), "SPI_CTRL ignored during a transfer; PWM over SCK; SPI off");
        expect_line("wdog");
        expect_line("lock Y");
        get_line(200000);
        chk(got && line_is("kicked") && bites == 0, "eight kicks in time: no reset");
        expect_line("starve");
        // from now on the application uses BOOT and the latency straps as inputs
        ui_in[7] = 1'b1; ui_in[2:0] = 3'd5;

        $display("[boot 2: after the starved watchdog]");
        expect_line("ready 000000f2");
        chk(bites == 1, "exactly one watchdog reset");
        expect_line("bite 1");
        expect_line("clr 000000f0");
        expect_line("badkey");

        $display("[boot 3: after the wrong key]");
        expect_line("ready 000000f2");
        chk(bites == 2, "the wrong key reset the chip at once");
        expect_line("bite 2");
        expect_line("done");
        repeat (2000) @(posedge clk);
        chk(dut.u_soc.g_cpu.u_core.halted === 1'b1 && dut.u_soc.g_cpu.u_core.illegal_q === 1'b0,
            "main() returned, the core halted, no illegal instruction");
        chk(held_clocks == 2 * 15, "each watchdog reset held for 15 clocks");
        chk(held_bad == 0, "while held, uo_out is 0x10 and both QSPI chip selects are high");
        chk(boot_fetch_bad == 0, "after each bite the core started from flash although BOOT was high");
        chk(u_psram.violations == 0, "RAM timing held throughout");
        $fwrite(tf, "E %0d\n", edge_n - 1);
        $fclose(tf);
        $display("        (%0d clocks, trace in %0s)", edge_n, trace);
        $display("\n%0d checks, %0d failures", checks, errors);
        if (errors == 0) $display("PERIPH TEST PASSED\n");
        else             $display("PERIPH TEST FAILED\n");
        $finish;
    end

    initial begin
        #60_000_000;            // 6M clocks
        $display("  FAIL  timed out\nPERIPH TEST FAILED");
        $finish;
    end
endmodule
