#!/usr/bin/env python3
"""audit_mutants.py — break the RTL on purpose and show the audit checks fail.

Each mutant is one textual edit to one source file. The script copies the
repository to a scratch directory, applies the edit, runs the make target
that should catch it, and counts the mutant as caught only if that target
exits non-zero. The original tree is never touched.

    python3 audit_mutants.py            # run every mutant
    python3 audit_mutants.py -k late    # only mutants whose name contains "late"

A mutant whose edit no longer applies (the source changed) is a failure too,
so the list cannot rot silently.
"""
import os, shutil, subprocess, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# (name, file, old text, new text, make target in test/)
#
# Not listed, because it is equivalent: keeping qspi_ctrl's stream_open
# through reset. A stream only continues when the address also equals
# next_seq_addr, which reset sets to 0xFFFFFF, and the wake-up read that
# follows every reset reopens the stream itself; no test can tell.
# Likewise the UART's tsh alone (the line shows it only while tbits is
# non-zero, and a new byte reloads it) or tbits alone (tsh resets to all
# ones, so the rest of the byte goes out as idle-high bits): the mutant
# below keeps both, which does put the half-sent byte back on the line.
MUTANTS = [
    ("coverage: a slowed timebase ignores its fraction carry",
     "src/sync/sync_timebase.sv",
     "if (rate_neg) step = frac_co ? 32'd0 : 32'd1;",
     "if (rate_neg) step = 32'd1;",
     "unit"),
    ("coverage: the TRATE sign bit is dropped (a slow-down speeds up)",
     "src/sync/sync_timebase.sv",
     "rate_neg <= rate_in[31];",
     "rate_neg <= 1'b0;",
     "unit"),
    ("reset: a deadline stays armed through reset",
     "src/sync/sync_compare.sv",
     "armed[i]       <= 1'b0;\n                    deadline_m1[i] <= 32'hFFFF_FFFF;",
     "armed[i]       <= (armed[i] === 1'b1);\n                    deadline_m1[i] <= 32'hFFFF_FFFF;",
     "reset"),
    ("reset: a trigger pulse carries on through reset",
     "src/sync/sync_compare.sv",
     "pulse_cnt[i] <= '0;",
     "pulse_cnt[i] <= $isunknown(pulse_cnt[i]) ? '0 : pulse_cnt[i];",
     "reset"),
    ("reset: the event queue keeps its contents",
     "src/sync/sync_event_fifo.sv",
     "cnt      <= '0;",
     "cnt      <= $isunknown(cnt) ? '0 : cnt;",
     "reset"),
    ("reset: the timebase keeps counting from where it was",
     "src/sync/sync_timebase.sv",
     "now      <= 32'd0;",
     "now      <= $isunknown(now) ? 32'd0 : now;",
     "reset"),
    ("reset: the UART keeps sending a half-sent byte",
     "src/periph/tp_uart.sv",
     "tbits <= 4'd0;\n            tsh   <= 10'h3FF;",
     "tbits <= $isunknown(tbits) ? 4'd0 : tbits;\n            tsh   <= $isunknown(tsh) ? 10'h3FF : tsh;",
     "reset"),
    ("reset: flash chip select stays where it was",
     "src/bus/qspi_ctrl.sv",
     "cs_flash_n    <= 1'b1;",
     "cs_flash_n    <= $isunknown(cs_flash_n) ? 1'b1 : cs_flash_n;",
     "reset"),
    ("reset: RAM chip select stays where it was",
     "src/bus/qspi_ctrl.sv",
     "cs_ram_n      <= 1'b1;\n            sck",
     "cs_ram_n      <= $isunknown(cs_ram_n) ? 1'b1 : cs_ram_n;\n            sck",
     "reset"),
    ("reset: pins keep the program's function select",
     "src/periph/tp_periph.sv",
     "gpio_sel <= 8'hFF;",
     "gpio_sel <= $isunknown(gpio_sel) ? 8'hFF : gpio_sel;",
     "reset"),
    ("syncdiff: trigger pulse one tick short",
     "src/sync/sync_compare.sv",
     "if (fire)                        pulse_cnt[i] <= pw;",
     "if (fire)                        pulse_cnt[i] <= pw - 1'b1;",
     "syncdiff"),
    ("syncdiff: TPOP returns the head even when the queue is empty",
     "src/sync/sync_unit.sv",
     "tp_pkg::TF3_POP:  t_rdata = fifo_empty ? 32'd0 : fifo_rdata;",
     "tp_pkg::TF3_POP:  t_rdata = fifo_rdata;",
     "syncdiff"),
    # The core's datapath against random programs (make isarand, sw/mkrandisa.py).
    # The first two slipped past the fixed program of make isa until
    # 2026-12-01 (its LH values had bit 15 equal to bit 7, its register
    # shifts were all by 4); mkisa.py now has a named case for each.
    ("isarand: a register shift drops rs2 bit 4 (shifts of 16+ wrong)",
     "src/core/tp_ncore.sv", "shamt[4] <= rs2_n[0];", "shamt[4] <= 1'b0;", "isarand"),
    ("isa: a register shift drops rs2 bit 4 (shifts of 16+ wrong)",
     "src/core/tp_ncore.sv", "shamt[4] <= rs2_n[0];", "shamt[4] <= 1'b0;", "isa"),
    ("isarand: LH sign-extends from bit 7",
     "src/core/tp_ncore.sv", "{{16{ld_half[15]}}, ld_half}", "{{16{ld_half[7]}}, ld_half}", "isarand"),
    ("isa: LH sign-extends from bit 7",
     "src/core/tp_ncore.sv", "{{16{ld_half[15]}}, ld_half}", "{{16{ld_half[7]}}, ld_half}", "isa"),
    ("isarand: SRA fills from bit 30",
     "src/core/tp_ncore.sv", "ir[30] && mdr[31];", "ir[30] && mdr[30];", "isarand"),
    ("isarand: signed compare takes the sign of b",
     "src/core/tp_ncore.sv", "? a_n[3] : sum_n[3];", "? b_n[3] : sum_n[3];", "isarand"),
    ("isarand: SH to the upper half enables the wrong lanes",
     "src/core/tp_ncore.sv", "dmem_be = mar[1] ? 4'b1100 : 4'b0011;", "dmem_be = mar[0] ? 4'b1100 : 4'b0011;", "isarand"),
    ("isarand: LH/LHU picks the half with address bit 0",
     "src/core/tp_ncore.sv", "assign ld_half = mar[1] ?", "assign ld_half = mar[0] ?", "isarand"),
    ("isarand: a 4-bit shift step fills one zero",
     "src/core/tp_ncore.sv", "{{4{sh_fill}}, mdr[31:4]}", "{{3{sh_fill}}, 1'b0, mdr[31:4]}", "isarand"),
    # sw/tp_apps.h at the pins (make apps): the chip's capture and trigger
    # hardware, and the library's own error reporting.
    ("apps: an event's edge-direction bit is inverted",
     "src/sync/sync_capture.sv", "assign evt_rise = rise;", "assign evt_rise = ~rise;", "apps"),
    ("apps: both-edge capture takes rising edges only",
     "src/sync/sync_capture.sv", "assign evt      = en & (both ? (rise | falling)",
     "assign evt      = en & (1'b0 ? (rise | falling)", "apps"),
    ("apps: trigger pulse one tick long",
     "src/sync/sync_compare.sv",
     "if (fire)                        pulse_cnt[i] <= pw;",
     "if (fire)                        pulse_cnt[i] <= pw + 1'b1;",
     "apps"),
    ("apps: tp_pulse_train ignores the LATE flag",
     "sw/tp_apps.h", "return !TP_STAT_LATE(tp_stat());", "return 1;", "apps"),
    ("apps: tp_wave_from_edges accepts two edges alike in a row",
     "sw/tp_apps.h", "if (pol == prev_pol) return TP_WAVE_LOST;", "if (0) return TP_WAVE_LOST;", "apps"),
    # Board qualification (make basys3-qualify): the program on the simulated
    # board, and the host checker against its simulated board.
    ("qualify: the train fires four pulses, not five",
     "sw/examples/basys3_qualify.c", "tp_pulse_train(0, tp_time() + 2000u, 1000u, 100u, 5u)",
     "tp_pulse_train(0, tp_time() + 2000u, 1000u, 100u, 4u)", "basys3-qualify"),
    ("qualify: 't' answers with half the timebase (a clock off by two)",
     "sw/examples/basys3_qualify.c", 'tp_printf("t %u\\n", (unsigned)now);',
     'tp_printf("t %u\\n", (unsigned)(now >> 1));', "basys3-qualify"),
    ("qualify: the RAM pattern is never written (the read-back must notice)",
     "sw/examples/basys3_qualify.c", "RAM_TEST[i] = 0x9E3779B9u * (i + 1u);",
     "RAM_TEST[i] = 0u;", "basys3-qualify"),
    ("qualify: the checker accepts any board clock",
     "fpga/basys3/qualify.py", "ok = abs(rate / CLOCK_HZ - 1) <= tol", "ok = True", "basys3-qualify"),
    ("qualify: the checker accepts any transcript that starts right",
     "fpga/basys3/qualify.py", "same = transcript == QUAL_EXPECT",
     'same = transcript.startswith("QUAL 1")', "basys3-qualify"),
    # Silicon bring-up ladder: tpboot.py's ladder against its simulated demo
    # board (make bridge), and the program loaded through the boot ROM at the
    # pins (make demoboard).
    ("bringup: the RAM program fires four TRIG0 pulses, not five (counted at the pin)",
     "sw/examples/basys3_qualify.c", "tp_pulse_train(0, tp_time() + 2000u, 1000u, 100u, 5u)",
     "tp_pulse_train(0, tp_time() + 2000u, 1000u, 100u, 4u)", "demoboard"),
    ("bringup: the program moves the UART off the boot ROM's divider",
     "sw/examples/basys3_qualify.c", "UART_DIV = BAUD_DIV;", "UART_DIV = BAUD_DIV + 4u;", "demoboard"),
    ("bringup: tpboot.py's expected transcript drifts from qualify.py's",
     "sw/demoboard/tpboot.py", '    "fib 144\\n"', '    "fib 145\\n"', "bridge"),
    ("bringup: the clock rung accepts any clock",
     "sw/demoboard/tpboot.py", "CLOCK_TOL = 0.01", "CLOCK_TOL = 1.0", "bridge"),
    ("bringup: the ladder climbs on past a failed pins rung",
     "sw/demoboard/tpboot.py", """"TX %d, HALT %d, ILLEGAL %d (want 1, 0, 0)" % (tx, halt, illegal)):
        return results""", """"TX %d, HALT %d, ILLEGAL %d (want 1, 0, 0)" % (tx, halt, illegal)):
        pass""", "bridge"),
    ("bringup: the program rung accepts any transcript that starts right",
     "sw/demoboard/tpboot.py", 'if not rung("program", transcript == QUAL_EXPECT,',
     'if not rung("program", transcript.startswith("QUAL 1"),', "bridge"),
    ("bringup: the capture rung accepts the two edges in either order",
     "sw/demoboard/tpboot.py", 'if [e[0] for e in ev] != ["R", "F"] or len(lines) != 3:',
     'if sorted(e[0] for e in ev) != ["F", "R"] or len(lines) != 3:', "bridge"),
    ("bringup: the capture rung ignores how far apart the edges are stamped",
     "sw/demoboard/tpboot.py", "if abs((ev[1][1] - ev[0][1]) - want) > CLOCK_TOL * want + CAPTURE_SLACK_US * per_us:",
     "if False:", "bridge"),
    ("bringup: the program captures rising edges only (checked at the pins)",
     "sw/examples/basys3_qualify.c", "tp_cfg((1u << CAP_CH) | (1u << 16));", "tp_cfg(1u << CAP_CH);", "demoboard"),
    ("qualify: the program captures on the wrong input (checked at the Basys 3 pins)",
     "sw/examples/basys3_qualify.c", "#define CAP_CH 4u", "#define CAP_CH 5u", "basys3-qualify"),
    ("fpga: the board ignores BTNC (reset pressed mid-qualification)",
     "fpga/basys3/basys3_top.sv", "wire rst_n = (por == 8'hFF) && !btn_sync[3];",
     "wire rst_n = (por == 8'hFF);", "basys3-qualify"),
    # Watchdog and PWM (make periph, the TIQORA_PERIPH_PLUS build): the C
    # program at the pins against sw/periph_model.py, and its transcript.
    ("periph: the watchdog times out one power of two late",
     "src/periph/tp_wdog.sv", "assign expire   = en && cnt[TOBASE + {28'd0, to}];",
     "assign expire   = en && cnt[TOBASE + 1 + {28'd0, to}];", "periph"),
    ("periph: a store of 0 turns the watchdog off",
     "src/periph/tp_wdog.sv", "if (wdata[0]) en <= 1'b1;", "en <= wdata[0];", "periph"),
    ("periph: a kick does not restart the timeout",
     "src/periph/tp_wdog.sv", "if (!en || (kick_we && wdata == KEY)) cnt <= '0;", "if (!en) cnt <= '0;", "periph"),
    ("periph: a wrong kick key is ignored",
     "src/periph/tp_wdog.sv", "assign bad_kick = en && kick_we && (wdata != KEY);", "assign bad_kick = 1'b0;", "periph"),
    ("periph: the watchdog's own reset clears FIRED",
     "src/periph/tp_wdog.sv", "bite_cnt <= bite_cnt - 4'd1;", "bite_cnt <= bite_cnt - 4'd1;\n            fired    <= 1'b0;", "periph"),
    ("periph: the chip reset is held one clock",
     "src/periph/tp_wdog.sv", "parameter logic [3:0]  BITE = 4'd15,", "parameter logic [3:0]  BITE = 4'd1,", "periph"),
    ("periph: a watchdog reset re-reads the BOOT pin",
     "src/tp_soc.sv", "assign boot = rst ? ui[7] : boot_q;", "assign boot = ui[7];", "periph"),
    ("periph: a watchdog reset re-reads the latency straps",
     "src/tp_soc.sv", "if (rst) rd_latency <= ui[2:0];", "if (`TP_RST_CORE) rd_latency <= ui[2:0];", "periph"),
    ("periph: PWM output high one count too long",
     "src/periph/tp_pwm.sv", "out[i] <= (cnt < duty_a);", "out[i] <= (cnt <= duty_a);", "periph"),
    ("periph: a new PWM duty applies mid-period",
     "src/periph/tp_pwm.sv", "out[i] <= (cnt < duty_a);", "out[i] <= (cnt < duty_s);", "periph"),
    ("periph: the prescaler ticks at the start of its count, not the end",
     "src/periph/tp_pwm.sv", "assign tick = &(pcnt | ~((7'd1 << pre) - 7'd1));",
     "assign tick = (pcnt & ((7'd1 << pre) - 7'd1)) == 7'd0;", "periph"),
    ("periph: the PWM counter is 15 bits",
     "src/periph/tp_pwm.sv", "cnt <= cnt + 16'd1;", "cnt <= (cnt + 16'd1) & 16'h7FFF;", "periph"),
    ("periph: channel 1 wins a shared pin",
     "src/periph/tp_pwm.sv", "for (int i = NCH - 1; i >= 0; i--)", "for (int i = 0; i < NCH; i++)", "periph"),
    ("periph: a PWM channel overrides a GPIO pin",
     "src/tp_soc.sv", "assign uo   = (gpio_sel & func) | (~gpio_sel & gpio_out);",
     "assign uo   = ((gpio_sel | pwm_mask) & func) | (~(gpio_sel | pwm_mask) & gpio_out);", "periph"),
    ("periph: PWM registers read back the period in place of the duty",
     "src/periph/tp_pwm.sv", "assign ch_q[32*i +: 32] = {duty_s, top_s};", "assign ch_q[32*i +: 32] = {top_s, top_s};", "periph"),
    # SPI master (make periph): the bench's slave, the transcript, and
    # sw/periph_model.py on every pin and every load
    ("periph: SPI ignores CPHA (modes 1 and 3 clock like 0 and 2)",
     "src/periph/tp_spi.sv", "sck   <= ~phase[0] ^ cpol ^ cpha;", "sck   <= ~phase[0] ^ cpol;", "periph"),
    ("periph: SPI sends bit 7 twice",
     "src/periph/tp_spi.sv", "mosi <= sh[6];", "mosi <= sh[7];", "periph"),
    ("periph: SPI reads MISO at the end of even half periods",
     "src/periph/tp_spi.sv", "if (phase[0]) begin", "if (!phase[0]) begin", "periph"),
    ("periph: SPI transfer ends a half period early",
     "src/periph/tp_spi.sv", "if (phase == 4'd15) begin", "if (phase == 4'd14) begin", "periph"),
    ("periph: a store to SPI_CTRL during a transfer changes it",
     "src/periph/tp_spi.sv", "end else if (ctrl_we && !busy) begin", "end else if (ctrl_we) begin", "periph"),
    ("periph: a store to SPI_DATA during a transfer restarts it",
     "src/periph/tp_spi.sv", "end else if (!last) begin",
     "end else if (data_we) begin\n            phase <= 4'd0;\n            hcnt  <= div;\n            sh    <= wdata[7:0];\n        end else if (!last) begin", "periph"),
    ("periph: SPI_DATA reads without BUSY",
     "src/periph/tp_spi.sv", "assign data_q = {busy, 23'd0, sh};", "assign data_q = {1'b0, 23'd0, sh};", "periph"),
    ("periph: SPI_CTRL resets to divider 2",
     "src/periph/tp_spi.sv", "parameter logic [7:0] DIV_RESET = 8'd3", "parameter logic [7:0] DIV_RESET = 8'd2", "periph"),
    ("periph: SCK shown on its pin without EN",
     "src/periph/tp_spi.sv", "if (en) begin", "if (1'b1) begin", "periph"),
    ("periph: MOSI wins a pin it shares with SCK",
     "src/periph/tp_spi.sv", "            pin_mask[mosi_pin] = 1'b1;\n            pin_val[mosi_pin]  = mosi;\n            pin_mask[sck_pin]  = 1'b1;\n            pin_val[sck_pin]   = sck;",
     "            pin_mask[sck_pin]  = 1'b1;\n            pin_val[sck_pin]   = sck;\n            pin_mask[mosi_pin] = 1'b1;\n            pin_val[mosi_pin]  = mosi;", "periph"),
    ("periph: SPI wins a pin a PWM channel is routed to",
     "src/periph/tp_periph.sv", "assign pwm_val  = (ch_mask & ch_val) | (~ch_mask & spi_mask & spi_val);",
     "assign pwm_val  = (~spi_mask & ch_mask & ch_val) | (spi_mask & spi_val);", "periph"),
    # Capture glitch filter (make filter): on in the general builds, off in
    # the tile, GPIO input unfiltered in both
    ("filter: the modes build leaves the glitch filter off",
     "src/tp_soc.sv", "`ifdef TIQORA_MODES\n`define TP_FILTW 2", "`ifdef TIQORA_MODES\n`define TP_FILTW 0", "filter"),
    ("filter: the peripherals build filters with one sample too few",
     "src/tp_soc.sv", "`elsif TIQORA_PERIPH_PLUS\n`define TP_FILTW 2", "`elsif TIQORA_PERIPH_PLUS\n`define TP_FILTW 1", "filter"),
    ("filter: the tile turns the filter on",
     "src/tp_soc.sv", "`else\n`define TP_FILTW 0", "`else\n`define TP_FILTW 2", "filter"),
    ("filter: GPIO input reads the filtered level in the general builds",
     "src/tp_soc.sv", "                pin_sync <= pin_s0;", "                pin_sync <= sync_status[23:16];", "filter"),
    # UART receive queue (make uartq): four bytes in the general builds,
    # one byte with newest-wins overrun in the tile
    ("uartq: the modes build keeps the one-byte receiver",
     "src/periph/tp_periph.sv", "`elsif TIQORA_MODES\n`define TP_UART_RXQ", "`elsif TIQORA_MODES\n`define TP_UART_RXQ_OFF", "uartq"),
    ("uartq: a full queue overwrites its newest byte",
     "src/periph/tp_periph.sv", "((rx_level != 3'd4) || rxq_pop)", "1'b1", "uartq"),
    ("uartq: a read when full does not make room for a landing byte",
     "src/periph/tp_periph.sv", "((rx_level != 3'd4) || rxq_pop)", "(rx_level != 3'd4)", "uartq"),
    ("uartq: reads return the newest byte instead of the oldest",
     "src/periph/tp_periph.sv", "assign rx_data  = rxq[rxq_rp];", "assign rx_data  = rxq[rxq_wp - 2'd1];", "uartq"),
    ("uartq: the overrun flag survives a read",
     "src/periph/tp_periph.sv", "else if (rd && addr == R_DATA)   rx_overrun <= 1'b0;", "else if (1'b0)   rx_overrun <= 1'b0;", "uartq"),
    ("uartq: the tile reports a queue level",
     "src/periph/tp_periph.sv", "`else\n            R_STAT:  rdata = {29'd0, rx_overrun, rx_valid, tx_busy};", "`else\n            R_STAT:  rdata = {26'd1, 3'd1, rx_overrun, rx_valid, tx_busy};", "uartq"),
    # the committed traces behind docs/images/filter_wave.svg and
    # uart_queue.svg must match what the benches print
    ("trace: the committed filter trace shows an event the RTL does not make",
     "docs/images/filter_trace_modes.txt", "pulse 1 clock 6 pin 0 sync 0 level 0 event 0",
     "pulse 1 clock 6 pin 0 sync 0 level 1 event 1", "filter-modes"),
    ("trace: the committed queue trace keeps a dropped byte",
     "docs/images/uart_queue_trace.txt", "410 land a4 read -- level 4 overrun 1",
     "410 land a4 read -- level 5 overrun 0", "uartq-periph"),
    # periodic deadlines (make period): TPER in the general builds only
    ("period: the next deadline counts from the clock it fired, not the deadline",
     "src/sync/sync_compare.sv", "deadline_m1[i] <= deadline_m1[i] + period[i];", "deadline_m1[i] <= now + period[i];", "period"),
    ("period: a periodic channel disarms after firing",
     "src/sync/sync_compare.sv", "                    if (period[i] != 32'd0)\n", "                    if (1'b0)\n", "period"),
    ("period: TPER writes every channel's period",
     "src/sync/sync_compare.sv", "else if (per_we && (per_sel == i[1:0]))    period[i] <= per_in;", "else if (per_we)    period[i] <= per_in;", "period"),
    ("period: a TPER write keeps the old period's bits",
     "src/sync/sync_compare.sv", "else if (per_we && (per_sel == i[1:0]))    period[i] <= per_in;", "else if (per_we && (per_sel == i[1:0]))    period[i] <= per_in | period[i];", "period"),
    ("period: the decoder traps TPER in the peripherals build",
     "src/core/tp_ncore.sv", "                             (f7 == tp_pkg::TCTL_CFG) || (f7 == tp_pkg::TCTL_PW) ||\n                             (f7 == tp_pkg::TCTL_PER);\n`else", "                             (f7 == tp_pkg::TCTL_CFG) || (f7 == tp_pkg::TCTL_PW);\n`else", "period"),
    ("period: TPER's rs2 is not checked for x16 and up",
     "src/core/tp_ncore.sv", "                      (is_xp && f3 == tp_pkg::TF3_CTL && f7 == tp_pkg::TCTL_PER) ||\n                      is_gpu", "                      is_gpu", "period"),
    ("trace: the committed latency trace has one deadline resume a clock later",
     "docs/images/latency_trace.txt", "deadline 3 offset 3 late 13", "deadline 3 offset 3 late 14", "latency"),
    ("trace: the committed watchdog trace shows the bite a clock late",
     "docs/images/wdog_trace.txt", "t 42074 reset", "t 42075 reset", "periph"),
    ("trace: the committed PWM pin trace shows an edge a clock late after a mid-period update",
     "docs/images/pwm_trace.txt", "panel 1 t 14 pin0 1 pin1 1", "panel 1 t 15 pin0 1 pin1 1", "periph"),
    ("trace: the committed SPI pin trace shows MISO a clock late in mode 0",
     "docs/images/spi_trace.txt", "frame 0 mode 0 t 232 ", "frame 0 mode 0 t 233 ", "periph"),
    ("trace: the committed period trace shows a firing a tick late",
     "docs/images/period_trace.txt", "ch 0 rise 160 ", "ch 0 rise 161 ", "period-periph"),
    ("icache: a store no longer invalidates a cached line (rewritten code runs stale)",
     "src/bus/tp_bus.sv", "assign inval = d_req && d_we && d_ext && valid[di] && (tag[di] == d_tag);",
     "assign inval = 1'b0;", "icache"),
    ("icache: the tag is not compared (two functions on one index mix up)",
     "src/bus/tp_bus.sv", "assign hit = c_ext && valid[ci] && (tag[ci] == c_tag) && !streamed;",
     "assign hit = c_ext && valid[ci] && !streamed;", "icache"),
    ("icache: the word the flash stream stands at is taken from the cache (slower)",
     "src/bus/tp_bus.sv", "assign hit = c_ext && valid[ci] && (tag[ci] == c_tag) && !streamed;",
     "assign hit = c_ext && valid[ci] && (tag[ci] == c_tag);", "icache"),
    ("icache: a flash load does not move the cache's copy of the stream position",
     "src/bus/tp_bus.sv", "s_next <= d_addr[23:2] + 22'd1;", "s_next <= s_next;", "icache"),
    ("gl: the timebase skips one tick (checked from the pins alone)",
     "src/sync/sync_timebase.sv", "now <= adj_we ? now_adj : now_step;",
     "now <= adj_we ? now_adj : (now == 32'd500 ? now + 32'd2 : now_step);", "timebase-pins"),
    ("gl: the timebase stands still for one clock (checked from the pins alone)",
     "src/sync/sync_timebase.sv", "now <= adj_we ? now_adj : now_step;",
     "now <= adj_we ? now_adj : (now == 32'd500 ? now : now_step);", "timebase-pins"),
]


def run(sel=None):
    caught = total = 0
    for name, path, old, new, target in MUTANTS:
        if sel and sel not in name:
            continue
        total += 1
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "r")
            shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "*.vvp", "*.vcd", "runs"))
            f = os.path.join(dst, path)
            src = open(f).read()
            if src.count(old) != 1:
                print(f"  FAIL  {name}: the edit does not apply to {path} ({src.count(old)} matches)")
                continue
            open(f, "w").write(src.replace(old, new))
            r = subprocess.run(["make", "-C", os.path.join(dst, "test"), target],
                               capture_output=True, text=True, errors="replace")
            ok = r.returncode != 0
            caught += ok
            out = (r.stdout + r.stderr).splitlines()
            fl = [l.strip() for l in out if l.strip().startswith("FAIL")]
            why = "\n          ".join(fl[:4]) if fl else (out[-1].strip() if out else "")
            print(f"  {'caught' if ok else 'FAIL  missed'}: {name} (make {target})")
            if ok:
                print(f"          {why}")
    print(f"\naudit mutants: {caught} of {total} caught")
    print("AUDIT MUTANTS PASSED" if caught == total and total else "AUDIT MUTANTS FAILED")
    return caught == total and total > 0


if __name__ == "__main__":
    sel = sys.argv[2] if sys.argv[1:2] == ["-k"] else None
    sys.exit(0 if run(sel) else 1)
