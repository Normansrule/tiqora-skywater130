// spi_proto.sv — ROADMAP.md cost prototype only (never built into the chip): an SPI
// (serial peripheral interface) master, mode 0, 8 bits, programmable clock divider.
`default_nettype none
module spi_proto (
    input  wire logic clk, rst,
    input  wire logic ctrl_we, data_we,
    input  wire logic [31:0] wdata,
    output logic [7:0] rx, output logic busy,
    output logic sclk, mosi, input wire logic miso
);
    logic [7:0] div, cnt, sh; logic [3:0] bits; logic ph;
    always_ff @(posedge clk) begin
        if (rst) begin div <= 8'd4; cnt <= 0; sh <= 0; bits <= 0; ph <= 0; sclk <= 0; rx <= 0; end
        else begin
            if (ctrl_we) div <= wdata[7:0];
            if (bits == 0) begin
                if (data_we) begin sh <= wdata[7:0]; bits <= 4'd8; cnt <= div; ph <= 0; end
            end else if (cnt <= 1) begin
                cnt <= div;
                if (!ph) begin sclk <= 1; ph <= 1; sh <= {sh[6:0], miso}; end
                else begin sclk <= 0; ph <= 0; bits <= bits - 4'd1; if (bits == 1) rx <= sh; end
            end else cnt <= cnt - 8'd1;
        end
    end
    assign busy = bits != 0;
    assign mosi = sh[7];
endmodule
