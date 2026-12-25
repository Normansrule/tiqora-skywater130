// qspi_seq_equiv.sv: qspi_ctrl (new) and qspi_ctrl_ref (before v34) side by side on the
// same inputs. syn/qspi_seq_equiv.ys exposes each one's stream_open and next_seq_addr
// as ports and proves, by k-induction from reset, that every output is equal on every
// clock and that while a stream is open both hold the same stream position. (Reset
// leaves them different, 0xFFFFFF before and 0xFFFFFC now, with no stream open.)
`default_nettype none
module qspi_seq_equiv (
    input  wire logic        clk, rst, req, we, dev,
    input  wire logic [23:0] addr,
    input  wire logic [31:0] wdata,
    input  wire logic [3:0]  be, sd_in,
    input  wire logic [2:0]  rd_latency,
    output logic             ok
);
    logic        a_rvalid, b_rvalid, a_sck, b_sck, a_csf, b_csf, a_csr, b_csr, a_wk, b_wk;
    logic [31:0] a_rdata, b_rdata;
    logic [3:0]  a_sdo, b_sdo, a_oe, b_oe;
    logic        a_open, b_open;
    logic [23:0] a_next, b_next;
    qspi_ctrl dut (.clk, .rst, .req, .addr, .we, .wdata, .be, .dev, .rd_latency,
        .rvalid(a_rvalid), .rdata(a_rdata), .sck(a_sck), .cs_flash_n(a_csf), .cs_ram_n(a_csr),
        .sd_out(a_sdo), .sd_oe(a_oe), .waking(a_wk), .sd_in,
        .stream_open(a_open), .next_seq_addr(a_next));
    qspi_ctrl_ref ref (.clk, .rst, .req, .addr, .we, .wdata, .be, .dev, .rd_latency,
        .rvalid(b_rvalid), .rdata(b_rdata), .sck(b_sck), .cs_flash_n(b_csf), .cs_ram_n(b_csr),
        .sd_out(b_sdo), .sd_oe(b_oe), .waking(b_wk), .sd_in,
        .stream_open(b_open), .next_seq_addr(b_next));
    assign ok = {a_rvalid, a_rdata, a_sck, a_csf, a_csr, a_sdo, a_oe, a_wk, a_open}
             == {b_rvalid, b_rdata, b_sck, b_csf, b_csr, b_sdo, b_oe, b_wk, b_open}
             && (!a_open || a_next == b_next);
endmodule
