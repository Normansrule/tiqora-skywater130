// uart_props.svh — spliced into a scratch copy of src/periph/tp_uart.sv
// (syn/formal/run.sh). Two ghost models, one per direction, for any divisor
// that software leaves alone while a byte is on the line:
// U1 (transmit): a ghost line driver starts a frame when the UART accepts
//    tx_start, and holds each of its ten bits (start 0, data LSB first, stop
//    1) for max(div, 1) clocks. The tx pin is that frame exactly, busy is high
//    exactly while it runs, and the line idles high otherwise.
// U2 (receive): a ghost sender drives rx with 8N1 frames of free data, at the
//    same divisor (four or more clocks a bit), and any idle time between them.
//    The receiver delivers every byte: rx_data is that byte and rx_valid rises
//    on the clock it samples the stop bit, mid-bit; rx_overrun is set exactly
//    when the previous byte had not been acknowledged.
// Frames with a bad stop bit and line glitches are left to simulation.
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);
    logic [11:0] f_div;                                     // the divisor holds still
    always @(posedge clk) f_div <= div;
    always @(*) if (f_past_ok) assume (div == f_div);

    // ---- U1: the transmitter against a ghost line driver
    wire  [11:0] f_len = (div == 12'd0) ? 12'd1 : div;
    logic        f_ton;
    logic [9:0]  f_tfr;
    logic [3:0]  f_tb;
    logic [11:0] f_tc;
    always @(posedge clk) begin
        if (rst) f_ton <= 1'b0;
        else if (!f_ton) begin
            if (tx_start) begin f_ton <= 1'b1; f_tfr <= {1'b1, tx_data, 1'b0}; f_tb <= 4'd0; f_tc <= 12'd0; end
        end else if (f_tc + 12'd1 == f_len) begin
            f_tc <= 12'd0;
            if (f_tb == 4'd9) f_ton <= 1'b0; else f_tb <= f_tb + 4'd1;
        end else f_tc <= f_tc + 12'd1;
    end
    wire [19:0] f_tsh = {10'h3FF, f_tfr} >> f_tb;
    always @(*) if (f_past_ok && !rst) begin
        assert (tx_busy == f_ton);
        assert (tx == (f_ton ? f_tfr[f_tb] : 1'b1));
        if (f_ton) begin                                   // what makes it inductive
            assert (f_tb <= 4'd9 && f_tc < f_len);
            assert (tbits == 4'd10 - f_tb);
            assert (tsh == f_tsh[9:0]);
            assert (((tcnt <= 12'd1) ? 12'd1 : tcnt) == f_len - f_tc);
        end
    end

`ifndef F_TX_ONLY
    // ---- U2: the receiver against a ghost sender of good 8N1 frames
    always @(*) assume (div >= 12'd4);
    (* anyseq *) logic       f_go;
    (* anyseq *) logic [7:0] f_byte;
    wire  [11:0] f_h = {1'b0, div[11:1]};                  // half a bit
    logic        f_son, f_last_ok, f_valid, f_ovr;
    logic [7:0]  f_sd, f_last;
    logic [3:0]  f_sb;
    logic [11:0] f_sc;
    wire  [9:0]  f_sfr = {1'b1, f_sd, 1'b0};
    always @(*) if (f_past_ok && !rst) assume (rx == (f_son ? f_sfr[f_sb] : 1'b1));
    wire f_deliver = f_son && f_sb == 4'd9 && f_sc == f_h;  // the receiver's stop sample
    always @(posedge clk) begin
        if (rst) begin
            f_son <= 1'b0; f_valid <= 1'b0; f_ovr <= 1'b0; f_last_ok <= 1'b0;
        end else begin
            if (!f_son) begin
                if (f_go) begin f_son <= 1'b1; f_sd <= f_byte; f_sb <= 4'd0; f_sc <= 12'd0; end
            end else if (f_sc + 12'd1 == div) begin
                f_sc <= 12'd0;
                if (f_sb == 4'd9) f_son <= 1'b0; else f_sb <= f_sb + 4'd1;
            end else f_sc <= f_sc + 12'd1;
            if (rx_ack) begin f_valid <= 1'b0; f_ovr <= 1'b0; end
            if (f_deliver) begin
                f_last <= f_sd; f_last_ok <= 1'b1;
                f_valid <= 1'b1; f_ovr <= f_valid && !rx_ack;
            end
        end
    end
    wire [12:0] f_sum = {1'b0, f_sc} + {1'b0, rcnt};
    wire [3:0]  f_j   = 4'd9 - rbits;                        // data bits taken so far
    wire [7:0]  f_got = rsh >> (4'd8 - f_j);
    wire [7:0]  f_want = f_sd & ((8'd1 << f_j) - 8'd1);
    always @(*) if (f_past_ok && !rst) begin
        assert (rx_valid == f_valid && rx_overrun == f_ovr);
        if (f_last_ok) assert (rx_data == f_last);
        assert (rbusy == (f_son && !(f_sb == 4'd0 && f_sc == 12'd0) && !(f_sb == 4'd9 && f_sc > f_h)));
        if (f_son) assert (f_sb <= 4'd9 && f_sc < div);
        if (rbusy) begin                                   // sampling mid-bit, in step with the sender
            if (f_sc <= f_h) assert (f_sb == 4'd10 - rbits && f_sum == {1'b0, f_h} + 13'd1);
            else             assert (f_sb + 4'd1 == 4'd10 - rbits && f_sum == {1'b0, f_h} + 13'd1 + {1'b0, div});
            if (rbits <= 4'd9 && f_j != 4'd0) assert (f_got == f_want);
        end
    end
`endif
