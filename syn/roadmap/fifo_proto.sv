// fifo_proto.sv — ROADMAP.md cost prototype only (never built into the chip): the
// 4-deep byte FIFO (first in, first out) a UART receive FIFO would add.
`default_nettype none
module fifo_proto (
    input  wire logic clk, rst, push, pop,
    input  wire logic [7:0] din,
    output logic [7:0] dout, output logic [2:0] count, output logic ovr
);
    logic [7:0] mem [4]; logic [1:0] wp, rp;
    always_ff @(posedge clk) begin
        if (rst) begin wp <= 0; rp <= 0; count <= 0; ovr <= 0; end
        else begin
            if (push && count != 4) begin mem[wp] <= din; wp <= wp + 2'd1; end
            if (push && count == 4) ovr <= 1;
            if (pop && count != 0) rp <= rp + 2'd1;
            count <= count + {2'd0, push && count != 4} - {2'd0, pop && count != 0};
        end
    end
    assign dout = mem[rp];
endmodule
