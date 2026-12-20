// mac_props.svh — TPU mode's multiply-accumulate unit (tp_mac), spliced in by
// syn/formal/run.sh. A ghost accumulator follows docs/MODES.md. Its byte
// products use the Verilog signed multiply; mac_lane_props.svh proves, for
// every pair of bytes, that this equals the arithmetic definition (so this
// file can stay quick for the solver).
// T1 acc starts at 0; on a clock with en, TMAC adds the four signed byte
//    products (wrapping mod 2^32), TCLR clears, TSET loads a, every other op
//    leaves it; without en it never changes.
// T2 y is acc, except TRELU, which gives 0 for a negative acc.
    logic f_past_ok = 1'b0;
    always @(posedge clk) f_past_ok <= 1'b1;
    initial assume (rst);
    always @(*) if (!f_past_ok) assume (rst);
    logic [31:0] f_sum;
    always @(*) begin
        f_sum = 32'd0;
        for (int i = 3; i >= 0; i--)                       // the other order from the RTL's
            f_sum = f_sum + 32'($signed(b[8*i +: 8]) * $signed(a[8*i +: 8]));
    end
    logic [31:0] f_acc;
    always @(posedge clk)
        if (rst) f_acc <= 32'd0;
        else if (en && op == 3'd0) f_acc <= f_acc + f_sum;
        else if (en && op == 3'd3) f_acc <= 32'd0;
        else if (en && op == 3'd4) f_acc <= a;
    always @(*) if (f_past_ok && !rst) begin
        assert (acc == f_acc);
        assert (y == ((op == 3'd2 && $signed(f_acc) < 0) ? 32'd0 : f_acc));
    end
