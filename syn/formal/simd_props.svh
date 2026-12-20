// simd_props.svh — GPU mode's byte-lane unit (tp_simd), spliced in by
// syn/formal/run.sh and checked for every a, b and op (a combinational SAT
// proof). Each lane is written against its own reference, in a different
// spelling from the RTL: ten-bit sums, a subtraction as an added complement,
// a sixteen-bit product, comparisons as signs of a difference.
// G1 Every lane of y is its op applied to that lane's bytes of a and b alone,
//    exactly as docs/MODES.md lists the eight ops (no carry, borrow or
//    saturation crosses a lane).
    localparam f_past_ok = 1;   // marks the splice (run.sh checks for it)
    for (genvar i = 0; i < 4; i++) begin : g_f
        wire [9:0]  fx  = {2'b0, a[8*i +: 8]};
        wire [9:0]  fz  = {2'b0, b[8*i +: 8]};
        wire [9:0]  fs  = fx + fz;
        wire [9:0]  fd  = fx + {2'b0, ~b[8*i +: 8]} + 10'd1;      // x - z, bit 8 set when x >= z
        wire        fge = fd[8];
        wire [15:0] fp  = {8'd0, a[8*i +: 8]} * {8'd0, b[8*i +: 8]};
        wire [7:0]  fy  = y[8*i +: 8];
        always @(*) begin
            case (op)
                3'd0: assert (fy == fs[7:0]);
                3'd1: assert (fy == fd[7:0]);
                3'd2: assert (fy == (fs > 10'd255 ? 8'd255 : fs[7:0]));
                3'd3: assert (fy == (fge ? fx[7:0] : fz[7:0]));
                3'd4: assert (fy == (fge ? fz[7:0] : fx[7:0]));
                3'd5: assert (fy == 8'((fs + 10'd1) >> 1));
                3'd6: assert (fy == fp[7:0]);
                default: assert (fy == (fge ? fd[7:0] : 8'(fz - fx)));
            endcase
        end
    end
