// tb_tour.sv — the explorer's guided tours, recorded from the real RTL.
//
//   cd test && make tour
//
// Runs sw/mktour.py's program from the flash model, through the Tiny Tapeout
// pins exactly as tb_run does, checks every step the tours narrate, and
// writes one line per clock (+TRACE=file): the pins plus the internal
// signals the tours show. docs/tools/traces.py turns that file into the
// explorer's trace fixtures, so every value an animation shows is a value
// this simulation produced. Values are sampled on the falling clock edge,
// after the rising edge has updated every flip-flop; cycle 0 is the first
// rising edge after reset is released.
`default_nettype none
`timescale 1ns/1ps

module tb_tour;
    reg        clk = 1'b0, rst_n = 1'b0, ena = 1'b1;
    reg  [7:0] ui_in = 8'h08;              // UART RX idles high; latency 0; BOOT low
    wire [7:0] uo_out, uio_out, uio_oe;
    always #10 clk = ~clk;                 // 50 MHz

    wire sck  = uio_out[3];
    wire cs_f = uio_out[0];
    wire cs_r = uio_out[6];
    wire [3:0] flash_sd, psram_sd;
    wire [3:0] sd_bus = uio_oe[1] ? {uio_out[5], uio_out[4], uio_out[2], uio_out[1]}
                      : (!cs_f ? flash_sd : (!cs_r ? psram_sd : 4'hF));
    wire [7:0] uio_in = {2'b00, sd_bus[3], sd_bus[2], 1'b0, sd_bus[1], sd_bus[0], 1'b0};

    tt_um_normansrule_tiqora dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in),
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n));
    qspi_flash_model #(.DUMMY(4), .WORDS(512)) u_flash (
        .cs_n(cs_f), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(flash_sd));
    qspi_psram_model #(.DUMMY(6), .BYTES(4096)) u_psram (
        .cs_n(cs_r), .sck(sck), .ctrl_sd({uio_out[5], uio_out[4], uio_out[2], uio_out[1]}), .dev_sd(psram_sd));

    integer errors = 0, checks = 0;
    task chk(input cond, input [8*72:1] msg);
        begin
            checks = checks + 1;
            if (cond) $display("  ok    %0s", msg);
            else begin errors = errors + 1; $display("  FAIL  %0s", msg); end
        end
    endtask

    // ---------------------------------------------------------------- trace
    integer cycle = -4, fd = 0, hang_phase = 0, hang_mem = 0, hang_mem_max = 0;
    reg [8*256:1] tracefile;
    always @(negedge clk) if (fd != 0) begin
        $fwrite(fd, "%0d%s %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
            cycle, hang_phase ? "h" : "", rst_n, ui_in, uo_out, uio_out, uio_oe, uio_in,
            dut.u_soc.g_cpu.u_core.state, dut.u_soc.g_cpu.u_core.phase,
            {dut.u_soc.g_cpu.u_core.pc, 2'b00}, dut.u_soc.g_cpu.u_core.ir,
            dut.u_soc.g_cpu.u_core.a_n, dut.u_soc.g_cpu.u_core.bx_n, dut.u_soc.g_cpu.u_core.sum_n,
            dut.u_soc.g_cpu.u_core.cin, dut.u_soc.g_cpu.u_core.cout, dut.u_soc.g_cpu.u_core.rf_we,
            dut.u_soc.g_cpu.u_core.rf_wd,
            dut.u_soc.g_cpu.u_core.imem_req, dut.u_soc.g_cpu.u_core.imem_rvalid,
            dut.u_soc.g_cpu.u_core.imem_rdata, dut.u_soc.g_cpu.u_core.dmem_addr,
            dut.u_soc.g_cpu.u_core.dmem_req, dut.u_soc.u_qspi.state, dut.u_soc.u_qspi.waking,
            dut.u_soc.u_qspi.wstep, dut.u_soc.u_sync.now, (dut.u_soc.u_sync.u_cmp.deadline_m1[0] + 32'd1),
            dut.u_soc.u_sync.u_cmp.armed[0], dut.u_soc.u_sync.fifo_count[1], dut.u_soc.u_sync.fifo_count[0],
            dut.u_soc.u_sync.fifo_ovf, dut.u_soc.g_cpu.u_core.t_valid, dut.u_soc.g_cpu.u_core.t_rdata);
    end
    always @(posedge clk) if (rst_n) cycle <= cycle + 1;

    // ---------------------------------------------------------------- schematic probe
    // docs/tools/schematic.py draws deadline channel 0's logic from these
    // values: every wire it lights is read here, inside sync_compare, on the
    // same falling edge as the trace above. One line per clock while the
    // channel is being armed, is armed, or is counting its pulse out, and
    // for three clocks after, so the drawing can show the pin falling.
    integer pfd = 0, ptail = 0;
    reg [8*256:1] probefile;
    initial if ($value$plusargs("PROBE=%s", probefile)) begin
        pfd = $fopen(probefile, "w");
        $fwrite(pfd, "cycle now arm_we arm_sel arm_time arm_m1 dm1 reached fire armed pcnt pw pulse_we trig pin\n");
    end
    always @(negedge clk) if (pfd != 0 && rst_n) begin
        if (dut.u_soc.u_sync.u_cmp.arm_we || dut.u_soc.u_sync.u_cmp.armed[0] ||
            dut.u_soc.u_sync.u_cmp.pulse_cnt[0] != 0 || dut.u_soc.u_sync.u_cmp.g_cmp[0].fire) ptail = 4;
        if (ptail > 0) $fwrite(pfd, "%0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n", cycle,
            dut.u_soc.u_sync.now, dut.u_soc.u_sync.u_cmp.arm_we, dut.u_soc.u_sync.u_cmp.arm_sel,
            dut.u_soc.u_sync.u_cmp.arm_time, dut.u_soc.u_sync.u_cmp.arm_time_m1, dut.u_soc.u_sync.u_cmp.deadline_m1[0],
            dut.u_soc.u_sync.u_cmp.g_cmp[0].reached, dut.u_soc.u_sync.u_cmp.g_cmp[0].fire,
            dut.u_soc.u_sync.u_cmp.armed[0], dut.u_soc.u_sync.u_cmp.pulse_cnt[0], dut.u_soc.u_sync.u_cmp.pw,
            dut.u_soc.u_sync.u_cmp.pulse_we, dut.u_soc.u_sync.u_cmp.trig[0], uo_out[0]);
        if (ptail > 0) ptail = ptail - 1;
    end

    // ---------------------------------------------------------------- adder probe
    // docs/tools/adder_schematic.py draws the core's 4-bit adder from these:
    // one line per clock while an add or sub (OP, funct3 0) is in its pass,
    // the eight clocks in which the result is computed a nibble at a time.
    integer afd = 0;
    reg [8*256:1] aprobefile;
    initial if ($value$plusargs("APROBE=%s", aprobefile)) begin
        afd = $fopen(aprobefile, "w");
        $fwrite(afd, "cycle phase ir sub rs1_n rs2_n a_n b_n bx_n cin carry_q cout sum_n rf_we rf_wd\n");
    end
    always @(negedge clk) if (afd != 0 && rst_n && dut.u_soc.g_cpu.u_core.in_pass &&
                              dut.u_soc.g_cpu.u_core.ir[6:0] == 7'h33 && dut.u_soc.g_cpu.u_core.ir[14:12] == 3'd0 &&
                              dut.u_soc.g_cpu.u_core.ir[25] == 1'b0)
        $fwrite(afd, "%0d %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n", cycle,
            dut.u_soc.g_cpu.u_core.phase, dut.u_soc.g_cpu.u_core.ir, dut.u_soc.g_cpu.u_core.sub,
            dut.u_soc.g_cpu.u_core.rs1_n, dut.u_soc.g_cpu.u_core.rs2_n, dut.u_soc.g_cpu.u_core.a_n,
            dut.u_soc.g_cpu.u_core.b_n, dut.u_soc.g_cpu.u_core.bx_n, dut.u_soc.g_cpu.u_core.cin,
            dut.u_soc.g_cpu.u_core.carry_q, dut.u_soc.g_cpu.u_core.cout, dut.u_soc.g_cpu.u_core.sum_n,
            dut.u_soc.g_cpu.u_core.rf_we, dut.u_soc.g_cpu.u_core.rf_wd);

    // ---------------------------------------------------------------- monitors
    integer trig_rise = -1, trig_width = 0, twait_at_deadline = -1, twait_exit = -1;
    integer ill_rise = -1, halt_rise = -1, ovf_rise = -1, max_count = 0;
    integer pops = 0;
    reg [31:0] pop_val [0:2];
    reg [31:0] deadline;
    always @(negedge clk) if (rst_n && !hang_phase) begin
        if (uo_out[0] && trig_rise < 0) begin
            trig_rise = cycle; deadline = (dut.u_soc.u_sync.u_cmp.deadline_m1[0] + 32'd1);
            chk(dut.u_soc.u_sync.now == deadline, "TRIG0 pin rises on exactly the deadline tick");
            twait_at_deadline = (dut.u_soc.g_cpu.u_core.state == 3'd3);
        end
        if (uo_out[0]) trig_width = trig_width + 1;
        if (trig_rise >= 0 && twait_exit < 0 && dut.u_soc.g_cpu.u_core.state != 3'd3) twait_exit = cycle;
        if (uo_out[6] && ill_rise < 0) ill_rise = cycle;
        if (uo_out[5] && halt_rise < 0) halt_rise = cycle;
        if (uo_out[3] && ovf_rise < 0) ovf_rise = cycle;
        if (dut.u_soc.u_sync.fifo_count > max_count) max_count = dut.u_soc.u_sync.fifo_count;
        if (dut.u_soc.g_cpu.u_core.t_valid && dut.u_soc.g_cpu.u_core.t_op == 3'd1 && pops < 3) begin
            pop_val[pops] = dut.u_soc.g_cpu.u_core.t_rdata; pops = pops + 1;
        end
    end

    // UART: decode what a terminal on uo_out[4] receives (8 clocks per bit)
    reg [7:0] rx_byte = 8'h00; integer rx_bytes = 0;
    always begin : terminal
        integer i;
        @(posedge clk);
        if (rst_n && dut.u_soc.u_periph.uart_tx === 1'b0 && cycle > 0) begin
            repeat (4) @(posedge clk);
            for (i = 0; i < 8; i = i + 1) begin repeat (8) @(posedge clk); rx_byte[i] = uo_out[4]; end
            repeat (8) @(posedge clk);
            rx_bytes = rx_bytes + 1;
        end
    end

    // capture stimulus: three rising edges, 4 clocks apart, once ILLEGAL is up
    integer edges_at = -1;
    always @(posedge clk) if (ill_rise >= 0 && !hang_phase) begin
        if (edges_at < 0) edges_at = cycle + 10;
        if (cycle == edges_at)      ui_in[0] <= 1'b1;
        if (cycle == edges_at + 4)  ui_in[1] <= 1'b1;
        if (cycle == edges_at + 8)  ui_in[2] <= 1'b1;
    end

    integer n, wake_clocks, ecall_word;
    // `waking` as it stood half a clock before each rising edge. Read on
    // the edge itself, it was the value before or after that edge's update
    // depending on the simulator (Icarus before, Verilator after).
    reg waking_n = 1'b1;
    always @(negedge clk) waking_n <= dut.u_soc.u_qspi.waking;
    initial begin
        $readmemh("tour.hex", u_flash.mem);
        if (!$value$plusargs("ECALL=%d", ecall_word)) ecall_word = -1;
        if ($value$plusargs("TRACE=%s", tracefile)) fd = $fopen(tracefile, "w");
        if (fd != 0) $fwrite(fd, "cycle rst_n ui_in uo_out uio_out uio_oe uio_in state phase pc ir a_n bx_n sum_n cin cout rf_we rf_wd imem_req imem_rvalid imem_rdata dmem_addr dmem_req q_state waking wstep now deadline0 armed0 qcount1 qcount0 ovf t_valid t_rdata\n");
        // Leave reset 1 ns after a rising edge: the flops first see it on the
        // next edge in every simulator, and the trace is the same as before.
        repeat (4) @(posedge clk);
        #1 rst_n = 1'b1;
        n = 0;
        while (waking_n && n < 2000) begin @(posedge clk); n = n + 1; end
        wake_clocks = n;
        chk(!dut.u_soc.u_qspi.waking, "the memory wake-up sequence finishes");
        chk(u_flash.cont === 1'b1 && u_psram.qpi === 1'b1, "flash in continuous read, RAM in QPI mode");
        n = 0;
        while (!uo_out[5] && n < 20000) begin @(posedge clk); n = n + 1; end
        repeat (12) @(posedge clk);
        chk(halt_rise >= 0 && dut.u_soc.g_cpu.u_core.pc == ecall_word, "the program reaches ECALL, not the fail handler");
        chk(rx_bytes == 1 && rx_byte == "K", "one UART byte 'K' at uo_out[4]");
        chk(trig_width == 8, "TRIG0 pulse is 8 ticks wide at the pin");
        chk(twait_at_deadline == 1 && twait_exit - trig_rise <= 2, "the core is parked in TWAIT at the deadline and leaves it");
        chk({u_psram.mem[3], u_psram.mem[2], u_psram.mem[1], u_psram.mem[0]} == 32'h22222221,
            "x9 + x10 = 0x22222221 reached RAM A, least significant byte first");
        chk(ill_rise >= 0, "the all-zero word raises ILLEGAL at uo_out[6]");
        chk(max_count == 2 && ovf_rise >= 0, "three events into a 2-deep queue: full at 2, OVF at uo_out[3]");
        chk(pop_val[0][31] == 1'b0 && pop_val[0][30:28] == 3'd0 && pop_val[0][27] == 1'b1,
            "first TPOP: hardware event, channel 0, rising");
        chk(pop_val[1][30:28] == 3'd1 && pop_val[1][26:0] - pop_val[0][26:0] == 27'd4,
            "second TPOP: channel 1, timestamp exactly 4 ticks later");
        chk(pop_val[2] == 32'd0, "third TPOP: queue empty, reads 0");
        // ---- the error tour: an unmapped load reads 0, a jump there raises ILLEGAL ----
        $readmemh("tour_hang.hex", u_flash.mem);
        // ui_in[2:0] are the QSPI read latency while reset is held: put them
        // back to 0, or the chip boots with latency 7 and reads shifted words
        rst_n = 1'b0; cycle = -4; hang_phase = 1; ui_in = 8'h08;
        repeat (4) @(posedge clk);
        rst_n = 1'b1;
        n = 0; hang_mem = 0; hang_mem_max = 0;
        while (!uo_out[6] && n < 1500) begin
            @(posedge clk); n = n + 1;
            hang_mem = (dut.u_soc.g_cpu.u_core.state == 3'd5 && dut.u_soc.g_cpu.u_core.dmem_addr == 32'h5000_0000) ? hang_mem + 1 : 0;
            if (hang_mem > hang_mem_max) hang_mem_max = hang_mem;
        end
        repeat (40) @(posedge clk);
        chk(hang_mem_max > 0 && hang_mem_max < 8, "a load from 0x5000_0000 is answered within one pass (no stall in MEM)");
        chk({u_psram.mem[3], u_psram.mem[2], u_psram.mem[1], u_psram.mem[0]} == 32'h0,
            "the load reads 0: stored over 0x22222221 in RAM A");
        chk(uo_out[6] && !uo_out[5] && dut.u_soc.g_cpu.u_core.pc[31:28] == 4'd5,
            "jumping to 0x5000_0000 fetches 0: ILLEGAL rises, no HALT");
        rst_n = 1'b0; repeat (4) @(posedge clk);
        chk(dut.u_soc.g_cpu.u_core.state == 3'd0 && dut.u_soc.u_qspi.waking, "reset recovers: FETCH, memory wake-up restarts");
        rst_n = 1'b1; repeat (8) @(posedge clk);
        $display("  wake-up %0d clocks; deadline tick at cycle %0d; HALT at cycle %0d", wake_clocks, trig_rise, halt_rise);
        if (fd != 0) $fclose(fd);
        $display("%0d checks, %0d failures", checks, errors);
        if (errors == 0) $display("TOUR TRACE PASSED");
        else             $display("TOUR TRACE FAILED");
        $finish;
    end
endmodule
