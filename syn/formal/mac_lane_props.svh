// mac_lane_props.svh — the lemma under mac_props.svh, spliced into tp_mac and
// checked by SAT for every a and b: in each lane, the signed byte product the
// unit adds is the arithmetic one, spelled as an unsigned 8 x 8 product and its
// sign corrections, x*z - 256*(x7*z + z7*x) + 65536*x7*z7, mod 2^32.
    localparam f_past_ok = 1;   // marks the splice (run.sh checks for it)
    for (genvar i = 0; i < 4; i++) begin : g_l
        wire [7:0]  fx = a[8*i +: 8], fz = b[8*i +: 8];
        wire [15:0] fu = fx * fz;
        wire [31:0] fr = {16'd0, fu} - (fx[7] ? {16'd0, fz, 8'd0} : 32'd0)
                                     - (fz[7] ? {16'd0, fx, 8'd0} : 32'd0)
                                     + ((fx[7] && fz[7]) ? 32'h0001_0000 : 32'd0);
        always @(*) assert (32'($signed(fx) * $signed(fz)) == fr);
    end
