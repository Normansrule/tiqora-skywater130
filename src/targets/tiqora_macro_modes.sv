// tiqora_macro_modes.sv — the plain-pin macro with the CPU / GPU / TPU modes.
//
// The same pins and behaviour as tiqora_macro, built with TIQORA_MODES
// defined: the core then has the mode register and the GPU (byte SIMD,
// custom-2) and TPU (MAC, custom-3) units of docs/MODES.md, switched by
// MGET / MSET (custom-1). The Tiny Tapeout tile never defines TIQORA_MODES
// (syn/tile_identity.sh); this module is the hard macro for a full sky130
// chip that has room for them (targets/sky130-macro-modes.toml).
//
// Contract
//   - Behaviour identical, pin for pin and every clock, to the Tiny Tapeout
//     top built with TIQORA_MODES: test/tb_targets.sv with TB_MODES runs both
//     in lockstep on the modes program (test/modes.hex) and checks every
//     result slot against sw/modes_model.py.
//   - Elaboration fails without TIQORA_MODES (the missing module below), so
//     this macro cannot be built without its modes by mistake.
//   - A separate module name, so a chip that holds both macros cannot
//     confuse their LEF and GDS.
//
// Cost: none beyond tiqora_macro; the modes logic is inside tp_ncore.
`default_nettype none

module tiqora_macro_modes (
`ifdef USE_POWER_PINS
    inout  wire       vccd1,           // 1.8 V core supply (Caravel naming)
    inout  wire       vssd1,           // core ground
`endif
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] gpio_in,         // as tiqora_macro
    output wire [7:0] gpio_out,
    output wire       qspi_sck,
    output wire       qspi_cs_flash_n,
    output wire       qspi_cs_rama_n,
    output wire       qspi_cs_ramb_n,
    output wire       qspi_ctl_oe,
    input  wire [3:0] qspi_sd_in,
    output wire [3:0] qspi_sd_out,
    output wire [3:0] qspi_sd_oe
);
`ifndef TIQORA_MODES
    // not a module: building this file without TIQORA_MODES stops here
    tiqora_macro_modes_needs_TIQORA_MODES u_no_modes ();
`endif

    tiqora_macro u_mac (
`ifdef USE_POWER_PINS
        .vccd1          (vccd1),
        .vssd1          (vssd1),
`endif
        .clk            (clk),
        .rst_n          (rst_n),
        .gpio_in        (gpio_in),
        .gpio_out       (gpio_out),
        .qspi_sck       (qspi_sck),
        .qspi_cs_flash_n(qspi_cs_flash_n),
        .qspi_cs_rama_n (qspi_cs_rama_n),
        .qspi_cs_ramb_n (qspi_cs_ramb_n),
        .qspi_ctl_oe    (qspi_ctl_oe),
        .qspi_sd_in     (qspi_sd_in),
        .qspi_sd_out    (qspi_sd_out),
        .qspi_sd_oe     (qspi_sd_oe)
    );
endmodule : tiqora_macro_modes
