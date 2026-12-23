// tiqora_macro_periph.sv — the plain-pin macro with the watchdog and PWM.
//
// The same pins as tiqora_macro, built with TIQORA_PERIPH_PLUS defined: the
// peripherals then have the watchdog and the two pulse-width modulation
// (PWM) channels of docs/PERIPH.md (registers 0x24 to 0x34). No new pins:
// a PWM channel shows on a gpio_out pin in place of that pin's built-in
// function, and the watchdog's reset stays inside the chip. The Tiny
// Tapeout tile never defines TIQORA_PERIPH_PLUS (syn/tile_identity.sh);
// this module is the hard macro for a full sky130 chip that has room for
// them (targets/sky130-macro-periph.toml).
//
// Contract
//   - Behaviour identical, pin for pin and every clock, to the Tiny Tapeout
//     top built with TIQORA_PERIPH_PLUS: test/tb_targets.sv with TB_PERIPH
//     runs both in lockstep on the peripheral program (test/periph_gl.hex,
//     sw/mkperiphgl.py: PWM, then the watchdog starved and fed a wrong key,
//     three boots) and checks the macro's pins on every clock against
//     sw/periph_model.py and its register read-backs against the contract.
//   - Elaboration fails without TIQORA_PERIPH_PLUS (the missing module
//     below), so this macro cannot be built without its peripherals by
//     mistake.
//   - A separate module name, so a chip that holds two of the macros cannot
//     confuse their LEF and GDS.
//
// Cost: none beyond tiqora_macro; the peripherals are inside tp_periph.
`default_nettype none

module tiqora_macro_periph (
`ifdef USE_POWER_PINS
    inout  wire       vccd1,           // 1.8 V core supply (Caravel naming)
    inout  wire       vssd1,           // core ground
`endif
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] gpio_in,         // as tiqora_macro
    output wire [7:0] gpio_out,        // a PWM channel may stand in for a function
    output wire       qspi_sck,
    output wire       qspi_cs_flash_n,
    output wire       qspi_cs_rama_n,
    output wire       qspi_cs_ramb_n,
    output wire       qspi_ctl_oe,
    input  wire [3:0] qspi_sd_in,
    output wire [3:0] qspi_sd_out,
    output wire [3:0] qspi_sd_oe
);
`ifndef TIQORA_PERIPH_PLUS
    // not a module: building this file without TIQORA_PERIPH_PLUS stops here
    tiqora_macro_periph_needs_TIQORA_PERIPH_PLUS u_no_periph ();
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
endmodule : tiqora_macro_periph
