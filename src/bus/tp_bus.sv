// tp_bus.sv — address decode and arbitration between the two masters.
//
// Masters : instruction fetch (read only) and the load/store unit.
// Slaves  : the external QSPI controller (flash + PSRAM), the sync unit
//           registers, and the GPIO/UART peripheral registers.
//
// Policy: the data port wins. Fetch is speculative and restartable, a load
// is not, and the core is already stalled waiting for it. Whoever starts a
// QSPI transaction owns the controller until it answers — `owner` holds the
// mux steady so a redirect changing the fetch PC mid-transaction cannot
// corrupt an address already on the wire.
//
// Sync unit and peripheral accesses never touch the QSPI controller and
// complete in a single clock.
`default_nettype none

module tp_bus
(
    input  wire  logic        clk,
    input  wire  logic        rst,

    // instruction master
    input  wire  logic        imem_req,
    input  wire  logic [31:0] imem_addr,
    input  wire  logic        imem_ready,   // the core can take a word this clock
    output logic              imem_rvalid,
    output logic [31:0]       imem_rdata,

    // data master
    input  wire  logic        dmem_req,
    input  wire  logic [31:0] dmem_addr,
    input  wire  logic        dmem_we,
    input  wire  logic [31:0] dmem_wdata,
    input  wire  logic [3:0]  dmem_be,
    output logic              dmem_rvalid,
    output logic [31:0]       dmem_rdata,

    // QSPI slave
    output logic              q_req,
    output logic [23:0]       q_addr,
    output logic              q_we,
    output logic [31:0]       q_wdata,
    output logic [3:0]        q_be,
    output logic              q_dev,        // 0 = flash, 1 = PSRAM
    input  wire  logic        q_rvalid,
    input  wire  logic [31:0] q_rdata,

    // sync unit slave
    output logic              reg_req,
    output logic [3:0]        reg_addr,
    output logic              reg_we,
    output logic [31:0]       reg_wdata,
    input  wire  logic [31:0] reg_rdata,
    // peripheral slave
    output logic              p_req,
    output logic [3:0]        p_addr,
    output logic              p_we,
    output logic [31:0]       p_wdata,
    input  wire  logic [31:0] p_rdata,
    // boot ROM: instruction fetch only, answers in the same clock
    output logic [5:0]        rom_addr,
    input  wire  logic [31:0] rom_data
);

    logic [3:0] d_dev, i_dev;
    assign d_dev = dmem_addr[31:28];
    assign i_dev = imem_addr[31:28];

    logic d_is_sync, d_is_periph, d_is_ext, i_is_ext, i_is_rom;
    assign d_is_sync   = (d_dev == tp_pkg::DEV_SYNC);
    assign d_is_periph = (d_dev == tp_pkg::DEV_PERIPH);
    assign d_is_ext  = (d_dev == tp_pkg::DEV_FLASH) || (d_dev == tp_pkg::DEV_PSRAM);
    assign i_is_ext  = (i_dev == tp_pkg::DEV_FLASH) || (i_dev == tp_pkg::DEV_PSRAM);
    assign i_is_rom  = (i_dev == tp_pkg::DEV_ROM);
    assign rom_addr  = imem_addr[7:2];

    // ---- sync unit path: single cycle ----
    assign reg_req   = dmem_req && d_is_sync;
    assign reg_addr  = dmem_addr[5:2];
    assign reg_we    = dmem_we;
    assign reg_wdata = dmem_wdata;

    // ---- peripheral path: single cycle ----
    assign p_req   = dmem_req && d_is_periph;
    assign p_addr  = dmem_addr[5:2];
    assign p_we    = dmem_we;
    assign p_wdata = dmem_wdata;

    // ---- QSPI ownership ----
    logic busy, owner;                 // owner: 0 = fetch, 1 = data

    // A prefetched instruction that arrives while the core is still busy is
    // HELD: the QSPI controller's receive register keeps the word until the
    // next transaction starts, so holding is one flag. No new fetch starts
    // while a word is held. A data access may still start; it overwrites the
    // register, so it drops the held word and the core refetches it.
    logic i_hold;
    logic start_d, start_i;
    assign start_d = !busy && dmem_req && d_is_ext;
    assign start_i = !busy && !i_hold && !start_d && imem_req && i_is_ext;

    always_ff @(posedge clk) begin
        if (rst) begin
            busy  <= 1'b0;
            owner <= 1'b0;
        end else if (!busy) begin
            if (start_d) begin busy <= 1'b1; owner <= 1'b1; end
            else if (start_i) begin busy <= 1'b1; owner <= 1'b0; end
        end else if (q_rvalid) begin
            busy <= 1'b0;
        end
    end

    always_ff @(posedge clk) begin
        if (rst)                                     i_hold <= 1'b0;
        else if (q_rvalid && !owner && !imem_ready)  i_hold <= 1'b1;
        else if (imem_ready || start_d)              i_hold <= 1'b0;
    end

    // While busy the mux follows `owner`; on the starting cycle it follows
    // the combinational grant, so the controller sees a stable request.
    logic use_data;
    assign use_data = busy ? owner : start_d;

    // Drop the request in the cycle the controller answers, otherwise it
    // sees req still high while it is back in its idle state and starts the
    // same transaction a second time.
    assign q_req   = (busy && !q_rvalid) || start_d || start_i;
    assign q_addr  = use_data ? dmem_addr[23:0] : imem_addr[23:0];
    assign q_we    = use_data ? dmem_we         : 1'b0;
    assign q_wdata = dmem_wdata;
    assign q_be    = use_data ? dmem_be         : 4'b1111;
    assign q_dev   = use_data ? (d_dev == tp_pkg::DEV_PSRAM) : (i_dev == tp_pkg::DEV_PSRAM);

    // ---- responses ----
    // Unmapped space (and the boot ROM, which has no data port) answers at
    // once with 0 and drops writes. Before this, a load or store there was
    // never answered and the core waited in S_MEM forever; a fetch there
    // gets 0x00000000, an illegal instruction, so ILLEGAL shows the stray
    // jump instead of the chip going silent (test/tb_unmapped.sv).
    logic d_is_none, i_is_none;
    assign d_is_none = !(d_is_sync || d_is_periph || d_is_ext);
    assign i_is_none = !(i_is_rom || i_is_ext);

    assign imem_rvalid = imem_ready && ((imem_req && (i_is_rom || i_is_none)) || (q_rvalid && !owner) || i_hold);
    assign imem_rdata  = i_is_rom ? rom_data : (i_is_none ? 32'h0 : q_rdata);

    assign dmem_rvalid = (dmem_req && (d_is_sync || d_is_periph || d_is_none)) ||  // same cycle
                         (q_rvalid && owner);
    assign dmem_rdata  = d_is_sync   ? reg_rdata :
                         d_is_periph ? p_rdata   :
                         d_is_none   ? 32'h0     : q_rdata;

    // Only addr[31:28] (device) and addr[23:0] (offset) are decoded; the
    // gap in the middle is unmapped address space by design.
    wire _unused = &{1'b0, imem_addr[27:24], dmem_addr[27:24], 1'b0};

endmodule : tp_bus

// tp_icache — a small direct-mapped instruction cache for the general builds.
//
// Why: code runs from a QSPI flash (or PSRAM) that streams sequential words
// cheaply but charges a full preamble (chip select, address, mode, dummy
// nibbles) after every taken branch and after every load or store, because
// the data access closes the instruction stream. A short loop pays that
// preamble on every iteration. Measured on the plain build, bench_kernel
// spends 43% of its clocks in FETCH and a fetch averages 28.8 clocks
// against 18 for a streamed word.
//
// What: LINES one-word lines, indexed by addr[2 +: IW], each with a tag of
// the device bit (flash or PSRAM) and the rest of the 24-bit offset. A loop
// of up to LINES words that fits without two words on one index runs from
// the cache after its first pass, whatever loads and stores it does.
//
// Where: between the core's instruction port and tp_bus. On a hit the word
// is answered in the same clock, like the boot ROM, and the request never
// reaches the bus, so the bus's own fetch/data policy is untouched. On a
// miss the request passes through unchanged; the word is written into its
// line in the clock the core takes it (the address is still stable then,
// which is the bus contract). Only flash and PSRAM addresses are cached.
//
// Policy: a hit is NOT used for the one word the flash stream is already
// positioned at, because that word costs only a streamed fetch and taking
// it from the cache would leave the stream behind, so the word after it
// would pay a full preamble instead. Measured with 4 lines and no such rule,
// bench_kernel got slower than with no cache (41.89 against 40.30 clocks per
// instruction). The cache keeps its own copy of where the stream is
// (qspi_ctrl's next_seq_addr/stream_open): a flash read, fetch or load,
// leaves it open at the next word; a PSRAM access or any store closes it. The
// copy only steers this choice; a wrong guess costs clocks, never a wrong
// word.
//
// Coherence: a store to flash or PSRAM whose index and tag match a line
// invalidates that line while the store is requested, so code copied into
// PSRAM (the loader) or rewritten in place is fetched fresh.
//
// Cost: LINES * (32 + TAGW + 1) flip-flops. Off in the Tiny Tapeout tile
// (tp_soc only instantiates it in the TIQORA_MODES and TIQORA_PERIPH_PLUS
// builds), whose netlist stays identical.
//
// It lives in this file, behind the general-build defines, so every file
// list (tile, macros, FPGA, atlas) stays as it was and the tile build reads
// the same tokens as before.
`ifdef TIQORA_MODES
`define TP_BUS_ICACHE
`endif
`ifdef TIQORA_PERIPH_PLUS
`define TP_BUS_ICACHE
`endif
`ifdef TP_BUS_ICACHE
/* verilator lint_off DECLFILENAME */

module tp_icache #(
    parameter int LINES = 8                 // power of two
) (
    input  wire  logic        clk,
    input  wire  logic        rst,

    // from the core
    input  wire  logic        c_req,
    input  wire  logic [31:0] c_addr,
    input  wire  logic        c_ready,
    output logic              c_rvalid,
    output logic [31:0]       c_rdata,

    // to tp_bus (same shape)
    output logic              b_req,
    output logic              b_ready,
    input  wire  logic        b_rvalid,
    input  wire  logic [31:0] b_rdata,

    // the core's data port, for invalidation
    input  wire  logic        d_req,
    input  wire  logic        d_we,
    input  wire  logic [31:0] d_addr
);
    localparam int IW   = $clog2(LINES);
    localparam int TAGW = 1 + 22 - IW;      // device bit + addr[23:2+IW]

    logic [31:0]     data  [LINES];
    logic [TAGW-1:0] tag   [LINES];
    logic [LINES-1:0] valid;

    // device decode and tags, for the fetch (c_) and the store (d_) address
    logic c_ext, d_ext, c_flash, d_flash;
    assign c_flash = (c_addr[31:28] == tp_pkg::DEV_FLASH);
    assign d_flash = (d_addr[31:28] == tp_pkg::DEV_FLASH);
    assign c_ext   = c_flash || (c_addr[31:28] == tp_pkg::DEV_PSRAM);
    assign d_ext   = d_flash || (d_addr[31:28] == tp_pkg::DEV_PSRAM);
    logic [TAGW-1:0] c_tag, d_tag;
    assign c_tag = {!c_flash, c_addr[23:2+IW]};
    assign d_tag = {!d_flash, d_addr[23:2+IW]};

    logic [IW-1:0] ci, di;
    assign ci = c_addr[2 +: IW];
    assign di = d_addr[2 +: IW];

    // where the flash stream stands (a copy of qspi_ctrl's view)
    logic [21:0] s_next;                    // word address, addr[23:2]
    logic        s_open;
    logic        streamed;                  // the bus would stream this word
    assign streamed = s_open && c_flash && (c_addr[23:2] == s_next);

    logic hit;
    assign hit = c_ext && valid[ci] && (tag[ci] == c_tag) && !streamed;

    assign b_req    = c_req   && !hit;
    assign b_ready  = c_ready && !hit;
    assign c_rvalid = hit ? c_ready : b_rvalid;
    assign c_rdata  = hit ? data[ci] : b_rdata;

    logic fill, inval;
    assign fill  = b_rvalid && c_ext;
    assign inval = d_req && d_we && d_ext && valid[di] && (tag[di] == d_tag);

    always_ff @(posedge clk) begin
        if (rst) begin
            valid <= '0;
        end else begin
            if (fill)  valid[ci] <= 1'b1;
            if (inval) valid[di] <= 1'b0;   // a store wins over a fill on the same clock
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            s_open <= 1'b0;
            s_next <= '0;
        end else if (b_rvalid && c_ext) begin
            s_open <= c_flash;
            s_next <= c_addr[23:2] + 22'd1;
        end else if (d_req && d_ext) begin
            s_open <= d_flash && !d_we;
            s_next <= d_addr[23:2] + 22'd1;
        end
    end

    always_ff @(posedge clk) begin
        if (fill) begin
            data[ci] <= b_rdata;
            tag[ci]  <= c_tag;
        end
    end

    wire _unused = &{1'b0, c_addr[27:24], c_addr[1:0], d_addr[27:24], d_addr[1:0], 1'b0};

endmodule : tp_icache
/* verilator lint_on DECLFILENAME */
`undef TP_BUS_ICACHE
`endif
