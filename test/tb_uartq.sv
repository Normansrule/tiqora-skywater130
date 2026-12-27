// tb_uartq.sv — the UART receive queue (docs/ROADMAP.md rank 5).
//
// Built three times (make uartq): the Tiny Tapeout tile (no define), which
// keeps one byte with newest-wins overrun, and TIQORA_MODES and
// TIQORA_PERIPH_PLUS, which queue four bytes first in, first out. The bench
// drives tp_periph's bus and its uart_rx pin directly at 8 clocks per bit.
//   1. five bytes arrive with nothing read:
//        tile:    RX_VALID, RX_OVERRUN, UART_DATA holds the fifth byte
//        general: RX_LEVEL 4, RX_OVERRUN, reads return bytes 1 to 4 in
//                 order, the first read clears RX_OVERRUN, then RX_VALID 0
//   2. general only: four bytes, one read, one more byte: RX_LEVEL 4 and no
//      overrun (the read freed a slot); the queue wraps its pointers
//   3. general only: full, and a read in the very clock a byte lands: the
//      byte takes the slot the read frees, so nothing is dropped
`timescale 1ns/1ps
`default_nettype none
module tb_uartq;
`ifdef TIQORA_PERIPH_PLUS
    localparam bit QUEUE = 1;
`elsif TIQORA_MODES
    localparam bit QUEUE = 1;
`else
    localparam bit QUEUE = 0;
`endif
    localparam int DIV = 8;
    reg clk = 0, rst = 1;
    reg req = 0, we = 0;
    reg [3:0] addr = 0;
    reg [31:0] wdata = 0;
    wire [31:0] rdata;
    reg rx = 1;
    wire [7:0] gpio_out, gpio_sel;
    wire uart_tx;
    integer errors = 0;
    always #5 clk = ~clk;

    tp_periph dut (
        .clk(clk), .rst(rst), .req(req), .addr(addr), .we(we), .wdata(wdata),
        .rdata(rdata), .gpio_in(8'h00), .gpio_out(gpio_out), .gpio_sel(gpio_sel),
        .uart_tx(uart_tx),
`ifdef TIQORA_PERIPH_PLUS
        .rst_ext(rst), .wdog_bite(), .pwm_mask(), .pwm_val(),
`endif
        .uart_rx(rx));

    task automatic chk(input logic cond, input string msg);
        if (cond) $display("  ok    %s", msg);
        else begin $display("  FAIL  %s", msg); errors = errors + 1; end
    endtask

    // one bus access; reads sample rdata in the access's own clock
    task automatic bus(input logic w, input logic [3:0] a, input logic [31:0] d,
                       output logic [31:0] q);
        @(negedge clk); req = 1; we = w; addr = a; wdata = d;
        #1 q = rdata;
        @(negedge clk); req = 0; we = 0;
    endtask

    task automatic send(input logic [7:0] b);
        integer i;
        rx = 0; repeat (DIV) @(posedge clk);
        for (i = 0; i < 8; i = i + 1) begin rx = b[i]; repeat (DIV) @(posedge clk); end
        rx = 1; repeat (DIV) @(posedge clk);
        repeat (2) @(posedge clk);                    // the byte lands, the queue takes it
    endtask

    logic [31:0] q, st;
    logic [7:0] e8;
    // +TRACE=file: one line per clock in which a byte lands or UART_DATA is
    // read, with the queue as it is after that clock (docs/tools/uart_queue.py
    // draws docs/images/uart_queue.svg from it)
`ifdef TIQORA_PERIPH_PLUS
    integer tf = 0, cyc = 0;
    string tname;
    initial if ($value$plusargs("TRACE=%s", tname)) tf = $fopen(tname, "w");
    always @(posedge clk) begin : trace
        logic land, rd0; logic [7:0] lb, rb; string ls, rs;
        cyc = cyc + 1;
        land = dut.u_valid; lb = dut.u_data;
        rd0 = req && !we && addr == 4'd3; rb = dut.rx_data;
        if (tf != 0 && !rst && (land || rd0)) begin
            ls = "land --"; rs = "read --";
            if (land) ls = $sformatf("land %02h", lb);
            if (rd0)  rs = $sformatf("read %02h", rb);
            #1 $fdisplay(tf, "%0d %s %s level %0d overrun %0d rp %0d wp %0d slots %02h %02h %02h %02h",
                cyc, ls, rs,
                dut.rx_level, dut.rx_overrun, dut.rxq_rp, dut.rxq_wp,
                dut.rxq[0], dut.rxq[1], dut.rxq[2], dut.rxq[3]);
        end
    end
    final if (tf != 0) $fclose(tf);
`endif
    integer k;
    initial begin
        repeat (3) @(posedge clk); rst = 0;
        bus(1, 4'd5, DIV, q);                          // UART_DIV
        // 1. five bytes, nothing read
        for (k = 0; k < 5; k = k + 1) send(8'hA0 + k[7:0]);
        bus(0, 4'd4, 0, st);
        if (!QUEUE) begin
            chk(st[2:0] == 3'b110, "tile: RX_VALID and RX_OVERRUN after five unread bytes");
            chk(st[5:3] == 3'd0, "tile: UART_STAT bits 5:3 stay 0");
            bus(0, 4'd3, 0, q);
            chk(q == 32'hA4, "tile: UART_DATA holds the newest byte (0xA4)");
            bus(0, 4'd4, 0, st);
            chk(st[2:1] == 2'b00, "tile: reading UART_DATA clears RX_VALID and RX_OVERRUN");
        end else begin
            chk(st[5:3] == 3'd4, "queue: RX_LEVEL is 4 after five unread bytes");
            chk(st[2:1] == 2'b11, "queue: RX_VALID and RX_OVERRUN (the fifth was dropped)");
            for (k = 0; k < 4; k = k + 1) begin
                bus(0, 4'd3, 0, q);
                e8 = 8'hA0 + k[7:0];
                chk(q == {24'd0, e8}, $sformatf("queue: read %0d returns 0x%02h, oldest first", k + 1, e8));
                bus(0, 4'd4, 0, st);
                chk(st[5:3] == 3 - k && st[2] == 1'b0,
                    $sformatf("queue: then RX_LEVEL %0d and RX_OVERRUN clear", 3 - k));
            end
            chk(st[1] == 1'b0, "queue: RX_VALID 0 once all four are read");
            bus(0, 4'd3, 0, q);
            bus(0, 4'd4, 0, st);
            chk(st[5:3] == 3'd0 && st[2:1] == 2'b00, "queue: a read when empty changes nothing");
            // 2. a read frees a slot; the pointers wrap
            for (k = 0; k < 4; k = k + 1) send(8'h50 + k[7:0]);
            bus(0, 4'd3, 0, q);
            chk(q == 32'h50, "queue: after the wrap the oldest byte is still first (0x50)");
            send(8'h54);
            bus(0, 4'd4, 0, st);
            chk(st[5:3] == 3'd4 && st[2] == 1'b0, "queue: one read made room, so a fifth byte fits with no overrun");
            for (k = 1; k < 5; k = k + 1) begin
                bus(0, 4'd3, 0, q);
                e8 = 8'h50 + k[7:0];
                chk(q == {24'd0, e8}, $sformatf("queue: then 0x%02h", e8));
            end
        end
        if (QUEUE) begin
            // 3. full, and a read in the very clock the next byte lands: the
            //    read frees the slot the landing byte takes, so nothing drops
            for (k = 0; k < 4; k = k + 1) send(8'h60 + k[7:0]);
            fork
                send(8'h64);
                begin
`ifdef TIQORA_PERIPH_PLUS
                    do @(negedge clk); while (!dut.u_valid);
`elsif TIQORA_MODES
                    do @(negedge clk); while (!dut.u_valid);
`endif
                    req = 1; we = 0; addr = 4'd3; #1 q = rdata;
                    @(negedge clk); req = 0;
                end
            join
            chk(q == 32'h60, "queue: the read in the landing clock returns 0x60");
            bus(0, 4'd4, 0, st);
            chk(st[5:3] == 3'd4 && st[2] == 1'b0, "queue: and the landing byte took the freed slot, no overrun");
            for (k = 1; k < 5; k = k + 1) begin
                bus(0, 4'd3, 0, q);
                e8 = 8'h60 + k[7:0];
                chk(q == {24'd0, e8}, $sformatf("queue: then 0x%02h", e8));
            end
        end
        if (errors == 0) $display("UART QUEUE BENCH (queue = %0d) PASSED", QUEUE);
        else $display("UART QUEUE BENCH: %0d checks FAILED", errors);
        $finish;
    end
    initial begin #2_000_000 $display("FAIL timeout"); $finish; end
endmodule
