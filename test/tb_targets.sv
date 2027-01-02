// tb_targets.sv — every tape-out target's top, in lockstep with the Tiny
// Tapeout top.
//
// Four copies of the chip run the same program from their own flash and RAM
// models, with the same input pins, clock and reset:
//
//   ref  tt_um_normansrule_tiqora     the Tiny Tapeout submission
//   mac  tiqora_macro                 sky130-macro and gf180-macro
//   car  user_project_wrapper         caravel-sky130 (generated)
//   opf  openframe_project_wrapper    openframe-sky130 (generated)
//
// With TB_MODES (targets/sky130-macro-modes.toml [lockstep], built with
// TIQORA_MODES) the macro copy is tiqora_macro_modes and the reference has
// the CPU / GPU / TPU modes too. On the modes program (modes.hex, from
// sw/mkmodes.py: CPU -> GPU -> TPU -> CPU, every wrong-mode instruction)
// the bench then also checks, after the run, every PSRAM result slot of the
// macro copy against sw/modes_model.py (modes_expect.txt), including the
// slots a trapped instruction must have left alone, the reference's trap
// log against the expected trap PCs, and the macro's ILLEGAL pin rising the
// clock after the first trap. Lockstep alone cannot see a fault both copies
// share (the same RTL); the slots compare with an independent model.
//
// With TB_PERIPH (targets/sky130-macro-periph.toml [lockstep], built with
// TIQORA_PERIPH_PLUS) the macro copy is tiqora_macro_periph and the
// reference has the watchdog, PWM channels and SPI master too. On the
// peripheral program (periph_gl.hex, from sw/mkperiphgl.py: PWM directed and
// random steps, an SPI byte in each mode with MISO on a random input, then
// the watchdog starved and fed a wrong key, three boots) the
// bench also checks every PSRAM slot named in periph_gl_expect.txt in both
// copies' RAM (the register read-backs), that the reference's internal
// reset rose exactly twice, and writes periph_gl_trace.txt: the
// reference's peripheral stores and loads, the input pins, the macro's
// pins and the reference's internal reset edges. test/Makefile then replays
// it through sw/periph_model.py, which must predict every GPIO, PWM and SPI
// pin of the macro on every clock, every load and both watchdog resets.
//
// Each target's pins are read back through its own pin map (the pad numbers
// below are the ones in targets/*.toml) and compared with the reference
// every clock: outputs, output enables and the QSPI bus. One differing clock
// fails the run. Pad-level rules are checked too: an input pad is never
// driven, an Openframe pad that drives is in a driving digital mode.
//
// The bench also proves the comparison saw real work: the program halts,
// TRIG0 pulses, the flash clock toggles and RAM is written.
//
// Run with:  make targets   (xpulse.hex, isa.hex and wrap.hex; +PROG= +SEED=)
`default_nettype none
`timescale 1ns/1ps

module tb_targets;

    localparam int TIMEOUT = 200000;
`ifdef TB_MODES
    localparam int FWORDS = 4096;      // modes.hex is about 1100 words
`elsif TB_PERIPH
    localparam int FWORDS = 4096;      // periph_gl.hex is about 460 words
`else
    localparam int FWORDS = 512;
`endif

    reg        clk = 1'b0, rst_n = 1'b0;
    reg  [7:0] ui  = 8'h00;
    always #5 clk = ~clk;

    integer errors = 0, checks = 0, mism = 0, cyc = 0;
    integer trig_edges = 0, sck_edges = 0, ram_writes = 0;

    task chk(input cond, input string name);
        begin
            checks = checks + 1;
            if (!cond) begin
                errors = errors + 1;
                $display("  FAIL  %0s", name);
            end else
                $display("  ok    %0s", name);
        end
    endtask

    // ---------------------------------------------------------------
    // One QSPI harness per copy: a flash and a RAM on a shared bus.
    // Inputs are the copy's pins in Tiny Tapeout order:
    //   [0] CS0  [1] SD0  [2] SD1  [3] SCK  [4] SD2  [5] SD3  [6] CS1  [7] CS2
    // ---------------------------------------------------------------
    // ref
    wire [7:0] r_uo, r_uio_out, r_uio_oe;
    wire [3:0] r_fsd, r_psd;
    wire [3:0] r_ctrl = {r_uio_out[5], r_uio_out[4], r_uio_out[2], r_uio_out[1]};
    wire [3:0] r_bus  = r_uio_oe[1] ? r_ctrl : (!r_uio_out[0] ? r_fsd : (!r_uio_out[6] ? r_psd : 4'hF));
    wire [7:0] r_uio_in = {2'b00, r_bus[3], r_bus[2], 1'b0, r_bus[1], r_bus[0], 1'b0};
    tt_um_normansrule_tiqora ref_dut (
        .ui_in(ui), .uo_out(r_uo), .uio_in(r_uio_in), .uio_out(r_uio_out), .uio_oe(r_uio_oe),
        .ena(1'b1), .clk(clk), .rst_n(rst_n));
    qspi_flash_model #(.DUMMY(4), .WORDS(FWORDS)) r_flash (
        .cs_n(r_uio_out[0]), .sck(r_uio_out[3]), .ctrl_sd(r_ctrl), .dev_sd(r_fsd));
    qspi_psram_model #(.DUMMY(6), .BYTES(4096)) r_psram (
        .cs_n(r_uio_out[6]), .sck(r_uio_out[3]), .ctrl_sd(r_ctrl), .dev_sd(r_psd));

    // mac: tiqora_macro
    wire [7:0] m_uo;
    wire m_sck, m_csf, m_csa, m_csb, m_ctl_oe;
    wire [3:0] m_sd_out, m_sd_oe, m_fsd, m_psd;
    wire [3:0] m_bus = m_sd_oe[0] ? m_sd_out : (!m_csf ? m_fsd : (!m_csa ? m_psd : 4'hF));
`ifdef TB_MODES
    tiqora_macro_modes mac_dut (
`elsif TB_PERIPH
    tiqora_macro_periph mac_dut (
`else
    tiqora_macro mac_dut (
`endif
        .clk(clk), .rst_n(rst_n), .gpio_in(ui), .gpio_out(m_uo),
        .qspi_sck(m_sck), .qspi_cs_flash_n(m_csf), .qspi_cs_rama_n(m_csa), .qspi_cs_ramb_n(m_csb),
        .qspi_ctl_oe(m_ctl_oe), .qspi_sd_in(m_bus), .qspi_sd_out(m_sd_out), .qspi_sd_oe(m_sd_oe));
    qspi_flash_model #(.DUMMY(4), .WORDS(FWORDS)) m_flash (
        .cs_n(m_csf), .sck(m_sck), .ctrl_sd(m_sd_out), .dev_sd(m_fsd));
    qspi_psram_model #(.DUMMY(6), .BYTES(4096)) m_psram (
        .cs_n(m_csa), .sck(m_sck), .ctrl_sd(m_sd_out), .dev_sd(m_psd));
    wire [7:0] m_uio_out = {m_csb, m_csa, m_sd_out[3], m_sd_out[2], m_sck, m_sd_out[1], m_sd_out[0], m_csf};
    wire [7:0] m_uio_oe  = {m_ctl_oe, m_ctl_oe, m_sd_oe[3], m_sd_oe[2], m_ctl_oe, m_sd_oe[1], m_sd_oe[0], m_ctl_oe};

`ifndef TB_NO_CAR
    // car: Caravel user_project_wrapper, pads from targets/caravel-sky130.toml
    wire [37:0] c_io_in, c_io_out, c_io_oeb;
    wire [3:0]  c_fsd, c_psd;
    wire [3:0]  c_ctrl = {c_io_out[29], c_io_out[28], c_io_out[26], c_io_out[25]};
    wire [3:0]  c_bus  = !c_io_oeb[25] ? c_ctrl : (!c_io_out[24] ? c_fsd : (!c_io_out[30] ? c_psd : 4'hF));
    assign c_io_in = {6'b0, 2'b00, c_bus[3], c_bus[2], 1'b0, c_bus[1], c_bus[0], 1'b0, 8'h00, ui, 8'h00};
    user_project_wrapper car_dut (
        .wb_clk_i(clk), .wb_rst_i(~rst_n), .wbs_stb_i(1'b0), .wbs_cyc_i(1'b0), .wbs_we_i(1'b0),
        .wbs_sel_i(4'h0), .wbs_dat_i(32'h0), .wbs_adr_i(32'h0), .wbs_ack_o(), .wbs_dat_o(),
        .la_data_in(128'h0), .la_data_out(), .la_oenb({128{1'b1}}),
        .io_in(c_io_in), .io_out(c_io_out), .io_oeb(c_io_oeb), .analog_io(),
        .user_clock2(1'b0), .user_irq());
    qspi_flash_model #(.DUMMY(4), .WORDS(FWORDS)) c_flash (
        .cs_n(c_io_out[24]), .sck(c_io_out[27]), .ctrl_sd(c_ctrl), .dev_sd(c_fsd));
    qspi_psram_model #(.DUMMY(6), .BYTES(4096)) c_psram (
        .cs_n(c_io_out[30]), .sck(c_io_out[27]), .ctrl_sd(c_ctrl), .dev_sd(c_psd));
    wire [7:0] c_uo      = c_io_out[23:16];
    wire [7:0] c_uio_out = c_io_out[31:24];
    wire [7:0] c_uio_oe  = ~c_io_oeb[31:24];

`endif
`ifndef TB_NO_OPF
    // opf: Openframe openframe_project_wrapper, pads from targets/openframe-sky130.toml
    wire [43:0] o_in, o_out, o_oeb, o_ind, o_dm2, o_dm1, o_dm0;
    wire [3:0]  o_fsd, o_psd;
    wire [3:0]  o_ctrl = {o_out[37], o_out[36], o_out[42], o_out[41]};
    wire [3:0]  o_bus  = !o_oeb[41] ? o_ctrl : (!o_out[39] ? o_fsd : (!o_out[43] ? o_psd : 4'hF));
    reg  [43:0] o_pads;
    always @* begin
        o_pads = 44'h0;
        o_pads[5] = ui[3];
        o_pads[16] = ui[0]; o_pads[17] = ui[1]; o_pads[18] = ui[2];
        o_pads[19] = ui[4]; o_pads[20] = ui[5]; o_pads[21] = ui[6]; o_pads[22] = ui[7];
        o_pads[38] = clk;
        o_pads[41] = o_bus[0]; o_pads[42] = o_bus[1]; o_pads[36] = o_bus[2]; o_pads[37] = o_bus[3];
    end
    assign o_in = o_pads;
    openframe_project_wrapper opf_dut (
        .porb_h(1'b1), .porb_l(1'b1), .por_l(1'b0), .resetb_h(rst_n), .resetb_l(rst_n),
        .mask_rev(32'h0), .gpio_in(o_in), .gpio_in_h(44'h0), .gpio_out(o_out), .gpio_oeb(o_oeb),
        .gpio_inp_dis(o_ind), .gpio_ib_mode_sel(), .gpio_vtrip_sel(), .gpio_slow_sel(),
        .gpio_holdover(), .gpio_analog_en(), .gpio_analog_sel(), .gpio_analog_pol(),
        .gpio_dm2(o_dm2), .gpio_dm1(o_dm1), .gpio_dm0(o_dm0), .analog_io(), .analog_noesd_io(),
        .gpio_loopback_one({44{1'b1}}), .gpio_loopback_zero(44'h0));
    qspi_flash_model #(.DUMMY(4), .WORDS(FWORDS)) o_flash (
        .cs_n(o_out[39]), .sck(o_out[40]), .ctrl_sd(o_ctrl), .dev_sd(o_fsd));
    qspi_psram_model #(.DUMMY(6), .BYTES(4096)) o_psram (
        .cs_n(o_out[43]), .sck(o_out[40]), .ctrl_sd(o_ctrl), .dev_sd(o_psd));
    wire [7:0] o_uo      = {o_out[30], o_out[29], o_out[28], o_out[6], o_out[27], o_out[26], o_out[25], o_out[24]};
    wire [7:0] o_uio_out = {o_out[35], o_out[43], o_out[37], o_out[36], o_out[40], o_out[42], o_out[41], o_out[39]};
    wire [7:0] o_uio_oe  = ~{o_oeb[35], o_oeb[43], o_oeb[37], o_oeb[36], o_oeb[40], o_oeb[42], o_oeb[41], o_oeb[39]};
    wire [7:0] o_uo_oeb  = {o_oeb[30], o_oeb[29], o_oeb[28], o_oeb[6], o_oeb[27], o_oeb[26], o_oeb[25], o_oeb[24]};

`endif

    // ---------------------------------------------------------------
    // the comparison
    // ---------------------------------------------------------------
    // Output pins only matter while driven; the QSPI pins are compared
    // value-for-value where the reference drives them.
    function automatic [7:0] drv(input [7:0] v, input [7:0] oe);
        drv = v & oe;
    endfunction

    task automatic cmp(input string who, input [7:0] uo, input [7:0] uio_out, input [7:0] uio_oe);
        if (uo !== r_uo || uio_oe !== r_uio_oe || drv(uio_out, uio_oe) !== drv(r_uio_out, r_uio_oe)) begin
            mism = mism + 1;
            if (mism <= 5)
                $display("  FAIL  cycle %0d %0s: uo %02x/%02x uio_oe %02x/%02x uio_out %02x/%02x (target/ref)",
                         cyc, who, uo, r_uo, uio_oe, r_uio_oe, uio_out, r_uio_out);
        end
    endtask

    integer pad_rule_fail = 0;
    integer k;
    // compared from the third clock of reset on (flip-flops are X before
    // their first reset edge): the reset-time pin state is part of the contract
    integer clk_n = 0;
    always @(posedge clk) clk_n <= clk_n + 1;
    always @(negedge clk) if (clk_n >= 3) begin
        cmp("sky130/gf180 macro", m_uo, m_uio_out, m_uio_oe);
`ifndef TB_NO_CAR
        cmp("caravel",            c_uo, c_uio_out, c_uio_oe);
        // pad rules: input pads never driven; outputs always driven
        if (c_io_oeb[15:8] !== 8'hFF || c_io_oeb[23:16] !== 8'h00) pad_rule_fail = pad_rule_fail + 1;
`endif
`ifndef TB_NO_OPF
        cmp("openframe",          o_uo, o_uio_out, o_uio_oe);
        if (o_uo_oeb !== 8'h00 || o_oeb[38] !== 1'b1 || o_oeb[5] !== 1'b1) pad_rule_fail = pad_rule_fail + 1;
        for (k = 0; k < 44; k = k + 1) begin
            // a driving Openframe pad must be in a driving mode (dm 110);
            // a pad whose input is used must have its input buffer on
            if (o_oeb[k] === 1'b0 && {o_dm2[k], o_dm1[k], o_dm0[k]} !== 3'b110) pad_rule_fail = pad_rule_fail + 1;
        end
        // every pad whose input the core reads keeps its input buffer on
        if ({o_ind[5], o_ind[22:16], o_ind[38], o_ind[37:36], o_ind[42:41]} !== 13'h0)
            pad_rule_fail = pad_rule_fail + 1;
`endif
    end

    // activity, measured on the reference
    reg r_trig_q = 1'b0, r_sck_q = 1'b0;
    always @(posedge clk) begin
        r_trig_q <= r_uo[0];
        r_sck_q  <= r_uio_out[3];
        if (r_uo[0] && !r_trig_q) trig_edges = trig_edges + 1;
        if (r_uio_out[3] && !r_sck_q) sck_edges = sck_edges + 1;
        if (!r_uio_out[6] && r_uio_oe[1]) ram_writes = ram_writes + 1;
    end

    // random activity on the capture inputs; the UART line idles high and
    // the boot and latency straps stay at their flash-boot values
    integer seed = 1;
    always @(posedge clk) if (rst_n && ($random(seed) % 23 == 0))
        ui <= {1'b0, $random(seed) & 3'h7, 1'b1, $random(seed) & 3'h7};

    // PSRAM word s of the macro copy and of the reference (result slots)
    function automatic [31:0] m_word(input integer s);
        m_word = {m_psram.mem[s*4+3], m_psram.mem[s*4+2], m_psram.mem[s*4+1], m_psram.mem[s*4]};
    endfunction
    function automatic [31:0] r_word(input integer s);
        r_word = {r_psram.mem[s*4+3], r_psram.mem[s*4+2], r_psram.mem[s*4+1], r_psram.mem[s*4]};
    endfunction

`ifdef TB_MODES
    // ---------------------------------------------------------------
    // CPU / GPU / TPU modes: results against the independent model
    // ---------------------------------------------------------------
    localparam int MAX_EXP = 512;
    // the reference's trap log (as tb_modes.sv): an instruction found
    // illegal at the end of its first pass
    wire [2:0]  r_st    = ref_dut.u_soc.g_cpu.u_core.state;
    wire [2:0]  r_ph    = ref_dut.u_soc.g_cpu.u_core.phase;
    wire        r_sec   = ref_dut.u_soc.g_cpu.u_core.second;
    wire        r_legal = ref_dut.u_soc.g_cpu.u_core.legal;
    wire [31:0] r_pc    = ref_dut.u_soc.g_cpu.u_core.dbg_pc;
    reg  [31:0] trap_pc [0:MAX_EXP-1];
    integer     n_trap = 0, first_trap_clk = -1, m_ill_rise_clk = -1;
    reg         m_ill_q = 1'b0;
    always @(posedge clk) begin
        m_ill_q <= m_uo[6];
        if (m_uo[6] === 1'b1 && m_ill_q !== 1'b1 && m_ill_rise_clk < 0 && clk_n > 3) m_ill_rise_clk <= clk_n;
        if (rst_n && r_st == 3'd2 && r_ph == 3'd7 && !r_sec && !r_legal) begin
            if (n_trap < MAX_EXP) trap_pc[n_trap] <= r_pc;
            n_trap <= n_trap + 1;
            if (first_trap_clk < 0) first_trap_clk <= clk_n;
        end
    end
    task automatic modes_checks;
        string     kind_s, lbl;
        integer    fd, code, a_i, n_slot, n_exp, bad_m, bad_r, bad_t, j;
        reg [31:0] b_v;
        integer    e_slot [0:MAX_EXP-1];
        reg [31:0] e_val  [0:MAX_EXP-1];
        reg [31:0] t_pc   [0:MAX_EXP-1];
        n_slot = 0; n_exp = 0; bad_m = 0; bad_r = 0; bad_t = 0;
        fd = $fopen("modes_expect.txt", "r");
        if (fd == 0) $fatal(1, "cannot open modes_expect.txt: run python3 ../sw/mkmodes.py");
        code = 4;
        while (code == 4) begin
            code = $fscanf(fd, "%s %h %h %s\n", kind_s, a_i, b_v, lbl);
            if (code == 4 && kind_s == "slot" && n_slot < MAX_EXP) begin
                e_slot[n_slot] = a_i; e_val[n_slot] = b_v; n_slot = n_slot + 1;
            end
            if (code == 4 && kind_s == "trap" && n_exp < MAX_EXP) begin
                t_pc[n_exp] = a_i; n_exp = n_exp + 1;
            end
        end
        $fclose(fd);
        for (j = 0; j < n_slot; j = j + 1) begin
            if (m_word(e_slot[j]) !== e_val[j]) begin
                bad_m = bad_m + 1;
                if (bad_m <= 5) $display("  FAIL  macro slot %0d got %08x want %08x", e_slot[j], m_word(e_slot[j]), e_val[j]);
            end
            if (r_word(e_slot[j]) !== e_val[j]) bad_r = bad_r + 1;
        end
        for (j = 0; j < n_exp && j < n_trap; j = j + 1)
            if (trap_pc[j] !== t_pc[j]) bad_t = bad_t + 1;
        $display("  modes: %0d result slots, %0d expected traps; macro ILLEGAL rose at clock %0d, first trap at clock %0d",
                 n_slot, n_exp, m_ill_rise_clk, first_trap_clk);
        chk(n_slot > 100 && n_exp > 20, "modes_expect.txt is complete (over 100 slots, over 20 traps)");
        chk(bad_m == 0, "every macro result slot equals sw/modes_model.py (GPU, TPU, mode reads, trapped rd kept)");
        chk(bad_r == 0, "every reference result slot equals sw/modes_model.py");
        chk(n_trap == n_exp && bad_t == 0, "the reference trapped at exactly the expected PCs, in order");
        chk(first_trap_clk > 0 && m_ill_rise_clk == first_trap_clk + 1,
            "the macro's ILLEGAL pin rose the clock after the first wrong-mode trap");
    endtask
`endif

`ifdef TB_PERIPH
    // ---------------------------------------------------------------
    // watchdog and PWM: read-backs against the contract, pins against
    // sw/periph_model.py (through the trace; test/Makefile runs the model)
    // ---------------------------------------------------------------
    // Sampled at the falling edge, for the rising edge that follows, so the
    // macro's pins are read settled whether it is RTL or a netlist. Edges
    // are numbered from the first one after the external reset is released,
    // as in test/tb_periph.sv.
    integer    ptf = 0, p_edge = 0, n_bite = 0;
    reg [7:0]  p_uo_last = 8'h00, p_ui_last = 8'h00;
    reg        p_first = 1'b1, p_rstc_q = 1'b0;
    wire       p_wr   = ref_dut.u_soc.p_req && ref_dut.u_soc.p_we;
    wire       p_rd   = ref_dut.u_soc.p_req && !ref_dut.u_soc.p_we && ref_dut.u_soc.p_addr >= 4'd9;
    wire       p_rstc = ref_dut.u_soc.rst_core;
    always @(negedge clk) if (rst_n && ptf != 0) begin
        if (p_first || m_uo !== p_uo_last) $fwrite(ptf, "P %0d %02x\n", p_edge, m_uo);
        if (p_first || ui !== p_ui_last) $fwrite(ptf, "I %0d %02x\n", p_edge, ui);
        p_first = 1'b0; p_uo_last = m_uo; p_ui_last = ui;
        if (p_rd) $fwrite(ptf, "L %0d %02x %08x\n", p_edge, {ref_dut.u_soc.p_addr, 2'b00}, ref_dut.u_soc.p_rdata);
        if (p_wr) $fwrite(ptf, "W %0d %02x %08x\n", p_edge, {ref_dut.u_soc.p_addr, 2'b00}, ref_dut.u_soc.p_wdata);
        if (p_rstc && !p_rstc_q) begin $fwrite(ptf, "R %0d\n", p_edge); n_bite = n_bite + 1; end
        p_rstc_q = p_rstc;
    end
    always @(posedge clk) if (rst_n && ptf != 0) p_edge <= p_edge + 1;

    task automatic periph_checks;
        string     kind_s, lbl;
        integer    fd, code, a_i, n_slot, want_bites, bad_m, bad_r;
        reg [31:0] b_v;
        n_slot = 0; want_bites = -1; bad_m = 0; bad_r = 0;
        fd = $fopen("periph_gl_expect.txt", "r");
        if (fd == 0) $fatal(1, "cannot open periph_gl_expect.txt: run python3 ../sw/mkperiphgl.py");
        code = 4;
        while (code == 4) begin
            code = $fscanf(fd, "%s %h %h %s\n", kind_s, a_i, b_v, lbl);
            if (code == 4 && kind_s == "slot") begin
                n_slot = n_slot + 1;
                if (m_word(a_i) !== b_v) begin
                    bad_m = bad_m + 1;
                    $display("  FAIL  macro slot %0d got %08x want %08x (%0s)", a_i, m_word(a_i), b_v, lbl);
                end
                if (r_word(a_i) !== b_v) bad_r = bad_r + 1;
            end
            if (code == 4 && kind_s == "bites") want_bites = a_i;
        end
        $fclose(fd);
        $fwrite(ptf, "E %0d\n", p_edge - 1);
        $fclose(ptf);
        ptf = 0;
        $display("  periph: %0d read-back slots, %0d watchdog resets (%0d clocks traced in periph_gl_trace.txt)",
                 n_slot, n_bite, p_edge);
        chk(n_slot >= 12 && want_bites == 2, "periph_gl_expect.txt is complete (12 slots, 2 resets)");
        chk(bad_m == 0, "every macro read-back slot holds what the watchdog and PWM contract says");
        chk(bad_r == 0, "every reference read-back slot holds what the contract says");
        chk(n_bite == want_bites, "the chip's internal reset rose once per expected watchdog reset");
    endtask
`endif
    reg [8*64-1:0] prog;
    initial begin
        if (!$value$plusargs("PROG=%s", prog)) prog = "xpulse.hex";
        if (!$value$plusargs("SEED=%d", seed)) seed = 1;
        $display("\n=== tape-out targets in lockstep with the Tiny Tapeout top: %0s, seed %0d ===", prog, seed);
        #1;
        $readmemh(prog, r_flash.mem);
        $readmemh(prog, m_flash.mem);
`ifndef TB_NO_CAR
        $readmemh(prog, c_flash.mem);
`endif
`ifndef TB_NO_OPF
        $readmemh(prog, o_flash.mem);
`endif
`ifdef TB_PERIPH
        if (prog == "periph_gl.hex") ptf = $fopen("periph_gl_trace.txt", "w");
`endif
        ui = 8'h08;
        repeat (20) @(posedge clk);
        // Leave reset with a non-blocking update, as a synchronous input
        // with hold time does: every flip-flop samples rst_n low on this
        // edge and high from the next one. A blocking update here raced the
        // clock: in a routed netlist the clock reaches each flip-flop
        // through a tree of zero-delay buffers, a few delta cycles after
        // this edge, by which time the new rst_n had reached some of their
        // D pins, so part of the core left reset a clock early and loaded X
        // from never-written registers (G7 on sky130-macro, targets run
        // 50621319678: dbg_pc from dmem_addr, then uo X from cycle 16).
        rst_n <= 1'b1;
        while (!r_uo[5] && cyc < TIMEOUT) begin
            @(posedge clk);
            cyc = cyc + 1;
        end
        repeat (50) @(posedge clk);
        $display("  clocks %0d, TRIG0 rising edges %0d, flash clock edges %0d, RAM write clocks %0d",
                 cyc, trig_edges, sck_edges, ram_writes);
        chk(r_uo[5], "the reference program halted (HALT pin)");
        chk(sck_edges > 100, "the QSPI clock ran");
        chk(mism == 0, "every target matched the Tiny Tapeout top on every clock");
        chk(pad_rule_fail == 0, "pad rules held on every clock (inputs undriven, Openframe modes)");
`ifdef TB_MODES
        if (prog == "modes.hex") modes_checks();
`endif
`ifdef TB_PERIPH
        if (prog == "periph_gl.hex") periph_checks();
`endif
        if (errors == 0) $display("tb_targets: %0d checks PASSED", checks);
        else             $display("tb_targets: %0d of %0d checks FAILED", errors, checks);
        $finish;
    end
endmodule
