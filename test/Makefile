# Makefile — test runner for Tiqora.
#
#   make            cocotb + Icarus, the Tiny Tapeout standard flow
#   make sim        every pure-Verilog self-checking testbench
#                   (no cocotb needed; these are the ones to run first)
#   make lint       Verilator -Wall, must be clean
#   make synth      Yosys elaboration + real flip-flop count
#   make area LIB=<sky130 .lib>   REAL sky130 cell area vs every tile size
#   make unit       block-level checks: timing unit, register file, UART, GPIO
#   make soc        system test: boots a program, checks trigger timing
#   make isa        every RV32I instruction against Python-computed results
#   make isarand    random RV32E programs against an independent Python model
#                   (sw/mkrandisa.py), ISARAND_SEEDS="1 2 3" to choose seeds
#   make stress     simultaneous capture, queue overflow, 2^32 rollover
#   make wrap       system-level rollover: TWAIT across the wrap
#   make unmapped   loads, stores and a jump where nothing answers: no hang
#   make xpulse     all eleven Xpulse instructions executed
#   make boot       UART bootloader: load a program over serial into RAM, run it
#   make wake       QSPI wake-up from cold, warm and pre-set memory states
#   make modes      CPU / GPU / TPU modes (the TIQORA_MODES build): every GPU and
#                   TPU instruction against sw/modes_model.py, wrong-mode traps,
#                   switch latency, deadline edge across switches. SEED=n
#   make periph     watchdog and PWM (the TIQORA_PERIPH_PLUS build): a C program from
#                   flash drives PWM (directed and SEED-random steps), kicks then starves
#                   the watchdog; sw/periph_model.py predicts every driven pin and reset
#   make c          a Clang-compiled C program, from flash and over the UART bootloader
#                   (needs: pip install ziglang pyelftools)
#   make mcu        the chip used as a microcontroller: a C program from flash talks
#                   to a host over the UART, reads and drives pins, times edges
#   make run PROG=../sw/examples/hello.c
#                   compile any C file and run it on the simulated chip, output live
#   make act        the official RISC-V architecture tests, all 37 RV32E (~10 min)
#   make printf     tp_printf against Python's % formatting
#   make spi        software SPI reads a simulated W25Q128's JEDEC ID
#   make bridge     the demo-board bridge (sw/demoboard/tpboot.py) against a simulated chip
#   make timing     critical-path estimate from real cell delays (needs native yosys, LIB=...)
#   make GATES=yes  the cocotb tests on the post-hardening netlist
#   make targets    every tape-out target's top in lockstep with the Tiny Tapeout
#                   top, then the framework's own checks and mutants (targets/)
#   make prog       regenerate the .hex programs

SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SRC = ../src

RTL  = $(SRC)/tp_pkg.sv
RTL += $(SRC)/tp_drive.sv
RTL += $(SRC)/core/tp_nregfile.sv
RTL += $(SRC)/core/tp_ncore.sv
RTL += $(SRC)/sync/sync_timebase.sv
RTL += $(SRC)/sync/sync_capture.sv
RTL += $(SRC)/sync/sync_event_fifo.sv
RTL += $(SRC)/sync/sync_compare.sv
RTL += $(SRC)/sync/sync_unit.sv
RTL += $(SRC)/periph/tp_uart.sv
RTL += $(SRC)/periph/tp_periph.sv
RTL += $(SRC)/boot/tp_bootrom.sv
RTL += $(SRC)/bus/tp_bus.sv
RTL += $(SRC)/bus/qspi_ctrl.sv
RTL += $(SRC)/tp_soc.sv
RTL += $(SRC)/tt_um_normansrule_tiqora.sv

# cocotb: RTL by default; `make GATES=yes` runs the same tests on the
# gate-level netlist that Tiny Tapeout's CI copies in after hardening.
ifneq ($(GATES),yes)
SIM_BUILD        = sim_build/rtl
VERILOG_SOURCES  = $(RTL) qspi_model.sv tb.v
else
SIM_BUILD        = sim_build/gl
COMPILE_ARGS    += -DGL_TEST -DFUNCTIONAL -DUSE_POWER_PINS -DSIM -DUNIT_DELAY=\#1
VERILOG_SOURCES  = $(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/verilog/primitives.v
VERILOG_SOURCES += $(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v qspi_model.sv tb.v
endif

COMPILE_ARGS += -g2012
TOPLEVEL = tb
COCOTB_TEST_MODULES = test

# --- pure Verilog, no cocotb ------------------------------------------
.PHONY: period period-tile period-modes period-periph uartq uartq-tile uartq-modes uartq-periph filter-tile filter-modes filter-periph filter coverage gcc formal formal-mutants equiv warnings tour modes modes-lint periph periph-lint sim lint synth area unit soc isa isarand stress wrap unmapped xpulse boot wake c mcu apps reset bridge timing run act gl printf spi pytools readme latency cpi adjust shared syncref syncdiff docs prog clean-sim explorer targets targets-bench targets-gl blueprint basys3-qualify demoboard review timebase-pins
.PHONY: views views-lockstep views-page views-mutants views-memlat

sim: unit soc isa isarand stress wrap unmapped xpulse boot wake c mcu apps reset bridge demoboard printf spi readme latency cpi icache adjust modes periph filter uartq period tour shared syncref syncdiff docs
	@echo ""
	@echo "all testbenches finished — check for FAILED above"

lint: modes-lint periph-lint
	verilator --lint-only -Wall --timing $(RTL) --top-module tt_um_normansrule_tiqora

# Zero tool warnings: Verilator -Wall and Yosys synthesis must both be silent.
warnings: lint
	cd .. && yosys -s syn/synth_check.ys > /tmp/tp_yosys_warn.log 2>&1 || { tail -20 /tmp/tp_yosys_warn.log; exit 1; }
	@if grep -i "warning" /tmp/tp_yosys_warn.log; then echo "FAIL  Yosys printed warnings"; exit 1; fi
	@echo "Verilator and Yosys: 0 warnings"

# The CPU / GPU / TPU build: the same RTL plus src/accel, with TIQORA_MODES
# defined. The Tiny Tapeout tile never defines it (syn/tile_identity.sh).
MODES_RTL = $(SRC)/tp_pkg.sv $(SRC)/accel/tp_simd.sv $(SRC)/accel/tp_mac.sv $(filter-out $(SRC)/tp_pkg.sv,$(RTL))
SEED ?= 1

modes-lint:
	verilator --lint-only -Wall --timing -DTIQORA_MODES $(MODES_RTL) --top-module tt_um_normansrule_tiqora

# The watchdog, PWM and SPI build: the same RTL plus tp_wdog, tp_pwm and tp_spi, with
# TIQORA_PERIPH_PLUS defined. The Tiny Tapeout tile never defines it either.
PLUS_RTL = $(SRC)/periph/tp_wdog.sv $(SRC)/periph/tp_pwm.sv $(SRC)/periph/tp_spi.sv $(RTL)

periph-lint:
	verilator --lint-only -Wall --timing -DTIQORA_PERIPH_PLUS $(PLUS_RTL) --top-module tt_um_normansrule_tiqora

PERIPH_SRCS = ../sw/crt0.S ../sw/lib/rt.c ../sw/examples/periph_e2e.c
periph_rand.h: FORCE
	python3 ../sw/mkperiph.py $(SEED) $@
periph_flash.elf: pytools periph_rand.h $(PERIPH_SRCS) ../sw/link.ld ../sw/tiqora.h ../sw/tp_io.h ../sw/tp_periph_plus.h
	$(ZCC) $(CFLAGS_C) -I$(CURDIR) -T ../sw/link.ld -Wl,--gc-sections -o $@ $(PERIPH_SRCS)
# The capture glitch filter (docs/ROADMAP.md rank 1): on (FILTW = 2) in the
# general builds, off in the tile; the GPIO input path unfiltered in both.
period: period-tile period-modes period-periph

period-tile:
	@sh iv.sh -g2012 -o tb_period_tile.vvp -s tb_period $(RTL) tb_period.sv
	sh vv.sh -n tb_period_tile.vvp

period-modes:
	@sh iv.sh -g2012 -DTIQORA_MODES -o tb_period_modes.vvp -s tb_period $(MODES_RTL) tb_period.sv
	sh vv.sh -n tb_period_modes.vvp

period-periph:
	@sh iv.sh -g2012 -DTIQORA_PERIPH_PLUS -o tb_period_periph.vvp -s tb_period $(PLUS_RTL) tb_period.sv
	sh vv.sh -n tb_period_periph.vvp +TRACE=period_trace.txt
	cmp period_trace.txt ../docs/images/period_trace.txt || { echo "*** the period trace moved: cp test/period_trace.txt docs/images/ and run python3 docs/tools/period_wave.py"; exit 1; }

uartq: uartq-tile uartq-modes uartq-periph

uartq-tile:
	@sh iv.sh -g2012 -o tb_uartq_tile.vvp -s tb_uartq $(RTL) tb_uartq.sv
	sh vv.sh -n tb_uartq_tile.vvp

uartq-modes:
	@sh iv.sh -g2012 -DTIQORA_MODES -o tb_uartq_modes.vvp -s tb_uartq $(MODES_RTL) tb_uartq.sv
	sh vv.sh -n tb_uartq_modes.vvp

uartq-periph:
	@sh iv.sh -g2012 -DTIQORA_PERIPH_PLUS -o tb_uartq_periph.vvp -s tb_uartq $(PLUS_RTL) tb_uartq.sv
	sh vv.sh -n tb_uartq_periph.vvp +TRACE=uartq_trace.txt
	cmp uartq_trace.txt ../docs/images/uart_queue_trace.txt || { echo "*** the queue trace moved: run make uartq-periph, then cp test/uartq_trace.txt docs/images/uart_queue_trace.txt and python3 docs/tools/uart_queue.py"; exit 1; }

filter: filter-tile filter-modes filter-periph

filter-tile:
	@sh iv.sh -g2012 -o tb_filter_tile.vvp -s tb_filter $(RTL) tb_filter.sv
	sh vv.sh -n tb_filter_tile.vvp +TRACE=filter_trace_tile.txt
	cmp filter_trace_tile.txt ../docs/images/filter_trace_tile.txt || { echo "*** the filter trace moved: cp test/filter_trace_tile.txt docs/images/ and run python3 docs/tools/filter_wave.py"; exit 1; }

filter-modes:
	@sh iv.sh -g2012 -DTIQORA_MODES -o tb_filter_modes.vvp -s tb_filter $(MODES_RTL) tb_filter.sv
	sh vv.sh -n tb_filter_modes.vvp +TRACE=filter_trace_modes.txt
	cmp filter_trace_modes.txt ../docs/images/filter_trace_modes.txt || { echo "*** the filter trace moved: cp test/filter_trace_modes.txt docs/images/ and run python3 docs/tools/filter_wave.py"; exit 1; }

filter-periph:
	@sh iv.sh -g2012 -DTIQORA_PERIPH_PLUS -o tb_filter_periph.vvp -s tb_filter $(PLUS_RTL) tb_filter.sv
	sh vv.sh -n tb_filter_periph.vvp

periph: periph_flash.hex
	python3 ../sw/periph_model.py
	@sh iv.sh -g2012 -DTIQORA_PERIPH_PLUS -o tb_periph.vvp -s tb_periph $(PLUS_RTL) qspi_model.sv tb_periph.sv
	sh vv.sh tb_periph.vvp +TRACE=periph_trace.txt
	python3 ../sw/periph_model.py periph_trace.txt 2
	python3 ../docs/tools/spi_wave.py --extract periph_trace.txt spi_trace.txt
	cmp spi_trace.txt ../docs/images/spi_trace.txt || { echo "*** the SPI pin trace moved: cp test/spi_trace.txt docs/images/ and run python3 docs/tools/spi_wave.py"; exit 1; }
	python3 ../docs/tools/pwm_wave.py --extract periph_trace.txt pwm_trace.txt
	cmp pwm_trace.txt ../docs/images/pwm_trace.txt || { echo "*** the PWM pin trace moved: cp test/pwm_trace.txt docs/images/ and run python3 docs/tools/pwm_wave.py"; exit 1; }
	python3 ../docs/tools/wdog_wave.py --extract periph_trace.txt wdog_trace.txt
	cmp wdog_trace.txt ../docs/images/wdog_trace.txt || { echo "*** the watchdog trace moved: cp test/wdog_trace.txt docs/images/ and run python3 docs/tools/wdog_wave.py"; exit 1; }
	@rm -f periph_trace.txt

modes:
	python3 ../sw/modes_model.py
	python3 ../sw/mkmodes.py $(SEED)
	@sh iv.sh -g2012 -DTIQORA_MODES -o tb_modes.vvp -s tb_modes $(MODES_RTL) qspi_model.sv tb_modes.sv
	sh vv.sh -n tb_modes.vvp

area:
	cd .. && bash syn/area_sky130.sh $(LIB)

prog:
	python3 ../sw/mkprog.py prog.hex
	python3 ../sw/mkhello.py hello.hex >/dev/null
	python3 ../sw/mkreenter.py reenter.hex >/dev/null
	python3 ../sw/mkisa.py  isa.hex
	python3 ../sw/mkwrap.py wrap.hex
	python3 ../sw/mkxpulse.py xpulse.hex
	python3 ../sw/mkunmapped.py unmapped.hex
	python3 ../sw/mkfsmcov.py fsmcov.hex
	python3 ../sw/mkfsmcov.py fsmcov_loop.hex --loop
	python3 ../sw/mkmodes.py $(SEED) >/dev/null
	python3 ../sw/mkperiphgl.py periph_gl.hex $(SEED)

unit:
	@sh iv.sh -g2012 -o tb_unit.vvp -s tb_unit $(RTL) tb_unit.sv
	sh vv.sh tb_unit.vvp

soc: prog
	@sh iv.sh -g2012 -o tb_soc.vvp -s tb_soc $(RTL) qspi_model.sv tb_soc.sv
	sh vv.sh tb_soc.vvp

isa: prog
	@sh iv.sh -g2012 -o tb_isa.vvp -s tb_isa $(RTL) qspi_model.sv tb_isa.sv
	sh vv.sh tb_isa.vvp

# Random programs: sw/mkrandisa.py writes 300 random RV32E instructions (ALU,
# shifts, loads/stores of every width, forward branches and jumps), runs them
# on its own Python instruction-set simulator and records every register and
# 32 scratch words. The RTL runs the same program from the flash model.
ISARAND_SEEDS ?= 1 2 3 4 5 6 7 8
isarand:
	@sh iv.sh -g2012 -o tb_isa.vvp -s tb_isa $(RTL) qspi_model.sv tb_isa.sv
	@n=0; for s in $(ISARAND_SEEDS); do \
	  python3 ../sw/mkrandisa.py $$s isarand_$$s.hex isarand_$$s.txt || exit 1; \
	  sh vv.sh tb_isa.vvp +HEX=isarand_$$s.hex +EXP=isarand_$$s.txt > isarand_$$s.log 2>&1 \
	    || { cat isarand_$$s.log; echo "*** isarand: seed $$s failed"; exit 1; }; \
	  grep -E '^[0-9]+ checks' isarand_$$s.log | sed "s/^/  seed $$s: /"; n=$$((n+1)); \
	done; echo "isarand: $$n seeds passed ($(ISARAND_SEEDS))"

stress:
	@sh iv.sh -g2012 -o tb_stress.vvp -s tb_stress $(RTL) tb_stress.sv
	sh vv.sh tb_stress.vvp

wrap: prog
	@sh iv.sh -g2012 -o tb_wrap.vvp -s tb_wrap $(RTL) qspi_model.sv tb_wrap.sv
	sh vv.sh tb_wrap.vvp

# loads, stores and a jump into address space nothing answers: no hang, ILLEGAL rises
unmapped: prog
	@sh iv.sh -g2012 -o tb_unmapped.vvp -s tb_unmapped $(RTL) qspi_model.sv tb_unmapped.sv
	sh vv.sh tb_unmapped.vvp

xpulse: prog
	@sh iv.sh -g2012 -o tb_xpulse.vvp -s tb_xpulse $(RTL) qspi_model.sv tb_xpulse.sv
	sh vv.sh tb_xpulse.vvp

# Tape-out targets (targets/*.toml, syn/targets/tapeout.py): the generated
# Caravel and Openframe tops and the plain macro run in lockstep with the
# Tiny Tapeout top, on three programs (Xpulse, every RV32E instruction, the
# timebase wrap); then the framework checks its rules and
# kills its mutants.
TARGET_RTL = $(RTL) $(SRC)/targets/tiqora_macro.sv $(SRC)/targets/tiqora_caravel_core.sv \
             $(SRC)/targets/user_project_wrapper.sv $(SRC)/targets/tiqora_openframe_core.sv \
             $(SRC)/targets/openframe_project_wrapper.sv

targets: prog
	python3 ../syn/targets/tapeout.py check
	verilator --lint-only -Wall --timing $(RTL) $(SRC)/targets/tiqora_macro.sv --top-module tiqora_macro
	verilator --lint-only -Wall --timing $(TARGET_RTL) --top-module user_project_wrapper
	verilator --lint-only -Wall --timing $(TARGET_RTL) --top-module openframe_project_wrapper
	verilator --lint-only -Wall --timing -DUSE_POWER_PINS $(TARGET_RTL) --top-module user_project_wrapper
	verilator --lint-only -Wall --timing -DUSE_POWER_PINS $(TARGET_RTL) --top-module openframe_project_wrapper
	verilator --lint-only -Wall --timing -DTIQORA_MODES $(MODES_TARGET_RTL) --top-module tiqora_macro_modes
	verilator --lint-only -Wall --timing -DTIQORA_PERIPH_PLUS $(PERIPH_TARGET_RTL) --top-module tiqora_macro_periph
	$(MAKE) --no-print-directory targets-bench
	$(MAKE) --no-print-directory targets-bench-modes
	$(MAKE) --no-print-directory targets-bench-periph
	python3 ../syn/targets/tapeout.py mutants
	python3 ../syn/targets/tapeout.py rtl-mutants

targets-bench:
	@sh iv.sh -g2012 -o tb_targets.vvp -s tb_targets $(TARGET_RTL) qspi_model.sv tb_targets.sv
	sh vv.sh tb_targets.vvp +PROG=xpulse.hex +SEED=$(SEED)
	sh vv.sh tb_targets.vvp +PROG=isa.hex +SEED=$(SEED)
	sh vv.sh tb_targets.vvp +PROG=wrap.hex +SEED=$(SEED)

# The CPU / GPU / TPU modes macro (targets/sky130-macro-modes.toml): the
# reference is the Tiny Tapeout top built with TIQORA_MODES too, and on
# modes.hex the bench checks every result slot and trap (TB_MODES). The
# variables are the ones the target's [lockstep] table gives G7.
MODES_TARGET_RTL = $(MODES_RTL) $(SRC)/targets/tiqora_macro.sv $(SRC)/targets/tiqora_macro_modes.sv
MODES_PROGS = modes.hex xpulse.hex isa.hex wrap.hex
targets-bench-modes:
	@sh iv.sh -g2012 -DTIQORA_MODES -DTB_MODES -DTB_NO_CAR -DTB_NO_OPF -o tb_targets_modes.vvp -s tb_targets $(TARGET_RTL) $(SRC)/accel/tp_simd.sv $(SRC)/accel/tp_mac.sv $(SRC)/targets/tiqora_macro_modes.sv qspi_model.sv tb_targets.sv
	@for p in $(MODES_PROGS); do sh vv.sh tb_targets_modes.vvp +PROG=$$p +SEED=$(SEED) || exit 1; done

# The watchdog and PWM macro (targets/sky130-macro-periph.toml): the
# reference is the Tiny Tapeout top built with TIQORA_PERIPH_PLUS too. On
# periph_gl.hex (sw/mkperiphgl.py) the bench checks the register read-backs
# and the watchdog resets (TB_PERIPH) and writes periph_gl_trace.txt, which
# sw/periph_model.py must match pin for pin (PERIPH_GL_MODEL, after every
# program that wrote it). The variables are the ones the target's
# [lockstep] table gives G7.
PERIPH_TARGET_RTL = $(PLUS_RTL) $(SRC)/targets/tiqora_macro.sv $(SRC)/targets/tiqora_macro_periph.sv
PERIPH_PROGS = periph_gl.hex xpulse.hex isa.hex wrap.hex
PERIPH_GL_MODEL = if [ -f periph_gl_trace.txt ]; then python3 ../sw/periph_model.py periph_gl_trace.txt 2 || exit 1; rm -f periph_gl_trace.txt; fi
targets-bench-periph:
	@sh iv.sh -g2012 -DTIQORA_PERIPH_PLUS -DTB_PERIPH -DTB_NO_CAR -DTB_NO_OPF -o tb_targets_periph.vvp -s tb_targets $(TARGET_RTL) $(SRC)/periph/tp_wdog.sv $(SRC)/periph/tp_pwm.sv $(SRC)/periph/tp_spi.sv $(SRC)/targets/tiqora_macro_periph.sv qspi_model.sv tb_targets.sv
	@for p in $(PERIPH_PROGS); do rm -f periph_gl_trace.txt; sh vv.sh tb_targets_periph.vvp +PROG=$$p +SEED=$(SEED) || exit 1; $(PERIPH_GL_MODEL); done

# Gate-level lockstep (python3 syn/targets/tapeout.py glsim TARGET): the same
# bench and programs with one target's netlist, on its PDK's cell models, in
# place of that target's RTL (GL_EXCLUDE). tapeout.py fills in the variables.
GL_NL ?=
GL_MODELS ?=
GL_DEFS ?=
GL_EXCLUDE ?=
# a target's [lockstep] table may add RTL to the bench and pick its programs
GL_RTL ?=
GL_PROGS ?= xpulse.hex isa.hex wrap.hex
targets-gl: prog
	@test -n "$(GL_NL)" || { echo "targets-gl: run it through tapeout.py glsim"; exit 2; }
	@sh iv.sh -g2012 $(GL_DEFS) -o tb_targets_gl.vvp -s tb_targets $(filter-out $(GL_EXCLUDE),$(TARGET_RTL)) $(GL_RTL) $(GL_NL) $(GL_MODELS) qspi_model.sv tb_targets.sv
	@for p in $(GL_PROGS); do rm -f periph_gl_trace.txt; sh vv.sh tb_targets_gl.vvp +PROG=$$p +SEED=$(SEED) || exit 1; $(PERIPH_GL_MODEL); done

FORCE:

clean-sim:
	rm -rf .zig-cache-test .zig-cache-act run_* tb_run_* readme_*
	rm -f *.vvp *.vcd
	rm -rf views_gl

# ---- "Inside a gate" (docs/site/views.html): every view checked against the next
# layout == transistors (KLayout LVS + an independent geometric check),
# transistors == liberty gate (switch level, every input), gates == RTL
# (lockstep on six runs), state diagrams == behaviour, ISA lens assembled,
# every link on the page resolves, the page itself in a browser, and mutants
# that each of those checks must catch. Needs: pip klayout ziglang pyelftools,
# GNU as, Icarus, node + Playwright (the page test is skipped without them).
# program:seed[:option]; BOOT starts in the ROM, RESETS adds random mid-run resets,
# RESETHUNT aims resets at states that last only a few clocks. fsmcov.hex
# (sw/mkfsmcov.py) shifts by every amount and loads at every width, for the
# arrows ordinary programs never take.
VIEWS_RUNS = prog.hex:1 xpulse.hex:2 wrap.hex:3 isa.hex:4 c_flash.hex:5 prog.hex:6:BOOT c_flash.hex:7:RESETS xpulse.hex:8:RESETS fsmcov.hex:9 fsmcov_loop.hex:10:RESETHUNT
VIEWS_CYCLES ?= 40000
views: views-lockstep views-memlat
	cd .. && python3 docs/tools/views_switch.py
	cd .. && python3 docs/tools/views_lvs.py
	cd .. && python3 test/views/mini_lvs.py
	cd .. && python3 docs/tools/views_isa.py --check
	cd .. && python3 docs/tools/views_build.py --check
	cd .. && python3 test/views/check_views.py
	$(MAKE) views-page
	$(MAKE) views-mutants

views-lockstep: prog
	mkdir -p views_gl
	rm -f views_gl/*
	python3 views/netlist_v.py views_gl G_
	@sh iv.sh -g2012 -o views_gl/tb_lockstep.vvp -s tb_lockstep $(RTL) qspi_model.sv views_gl/cells.v views_gl/netlist.v views/tb_lockstep.sv
	@for r in $(VIEWS_RUNS); do \
	  p=$${r%%:*}; rest=$${r#*:}; seed=$${rest%%:*}; opt=""; [ "$$rest" != "$$seed" ] && opt=+$${rest#*:}; \
	  sh vv.sh views_gl/tb_lockstep.vvp +PROG=$$p +CYCLES=$(VIEWS_CYCLES) +SEED=$$seed +FSMLOG=views_gl/fsm_$$seed.log $$opt > views_gl/run_$$seed.log 2>&1; st=$$?; \
	  grep -v 'Not enough words' views_gl/run_$$seed.log; \
	  [ $$st -eq 0 ] || exit 1; \
	done
	python3 views/fsm_check.py views_gl/fsm_*.log

# how long loads and stores stay in S_MEM over 300 random programs
# (sw/mkrandmem.py, tb_memlat.sv): evidence for the S_MEM -> S_PASS gap that
# docs/views/chip.json lists
views-memlat:
	cd .. && python3 test/memlat.py 300

views-page:
	@if node -e "require('playwright')" 2>/dev/null; then node views/page_test.js; else echo "views-page: Playwright not found, browser test skipped"; fi

views-mutants:
	cd .. && python3 test/views/mutants.py

# Only pull in the cocotb flow if cocotb is actually installed, so that
# `make sim` works on a machine that only has Icarus.
COCOTB_MAKEFILES := $(shell cocotb-config --makefiles 2>/dev/null)
ifneq ($(COCOTB_MAKEFILES),)
include $(COCOTB_MAKEFILES)/Makefile.sim
endif

boot: prog
	@sh iv.sh -g2012 -o tb_boot.vvp -s tb_boot $(RTL) qspi_model.sv tb_boot.sv
	sh vv.sh tb_boot.vvp
	cd .. && python3 sw/tpload.py selftest

wake: prog
	@sh iv.sh -g2012 -o tb_wake.vvp -s tb_wake $(RTL) qspi_model.sv tb_wake.sv
	sh vv.sh tb_wake.vvp

# ---- C programs, compiled with the Clang inside `pip install ziglang` ----
# Checked before any C build: which python3 is running, and whether it has the
# two packages. With more than one environment active (a venv on top of conda,
# say), python3 may not be the one you installed them into.
pytools:
	@python3 -c "import ziglang, elftools" 2>/dev/null || { \
	  echo "*** $$(command -v python3) cannot import ziglang and pyelftools."; \
	  echo "*** Install them into that Python:  python3 -m pip install ziglang pyelftools"; \
	  echo "*** or deactivate the extra environment, so python3 is the one that has them."; exit 1; }

# Test builds always compile from scratch, in a private cache that is wiped
# first. Zig's cache decides whether a header changed partly from its
# timestamp, and two edits inside the same second can be missed — which once
# made a restored source reuse a deliberately broken build. A test result has
# to come from the code on disk, so the tests never trust a cache.
# Each compile gets its own cache, named after its shell's process ID, so
# tests run in parallel (make -j) never delete each other's files.
ZIG_CACHE = $(CURDIR)/.zig-cache-test/$$$$
ZCC  = rm -rf $(ZIG_CACHE) && ZIG_GLOBAL_CACHE_DIR=$(ZIG_CACHE) ZIG_LOCAL_CACHE_DIR=$(ZIG_CACHE) python3 -m ziglang cc -target riscv32-freestanding-none -mcpu=generic_rv32+e-i -mabi=ilp32e
ZOBJ = python3 -m ziglang objcopy
CFLAGS_C = -Os -g -fno-unwind-tables -fno-asynchronous-unwind-tables -ffreestanding -nostdlib -fno-builtin -ffunction-sections -fdata-sections \
           -Wall -Wextra -DBAUD_DIV=8
C_SRCS = ../sw/crt0.S ../sw/lib/rt.c ../sw/examples/c_selftest.c

c_flash.elf: pytools $(C_SRCS) ../sw/link.ld ../sw/tiqora.h ../sw/tp_io.h
	$(ZCC) $(CFLAGS_C) -T ../sw/link.ld -Wl,--gc-sections -o $@ $(C_SRCS)
c_ram.elf: pytools $(C_SRCS) ../sw/link_ram.ld ../sw/tiqora.h ../sw/tp_io.h
	$(ZCC) $(CFLAGS_C) -T ../sw/link_ram.ld -Wl,--gc-sections -o $@ $(C_SRCS)
%.hex: %.elf
	python3 ../sw/rv32e_check.py $<
	$(ZOBJ) -O binary $< $*.bin
	python3 -c "import sys;d=open('$*.bin','rb').read();d+=b'\0'*((-len(d))%4);print('\n'.join('%08x'%int.from_bytes(d[i:i+4],'little') for i in range(0,len(d),4)))" > $@

MCU_SRCS = ../sw/crt0.S ../sw/lib/rt.c ../sw/examples/mcu_e2e.c
mcu_flash.elf: pytools $(MCU_SRCS) ../sw/link.ld ../sw/tiqora.h ../sw/tp_io.h
	$(ZCC) $(CFLAGS_C) -T ../sw/link.ld -Wl,--gc-sections -o $@ $(MCU_SRCS)
reset: mcu_flash.hex
	@sh iv.sh -g2012 -o tb_reset.vvp -s tb_reset $(RTL) qspi_model.sv tb_reset.sv
	sh vv.sh tb_reset.vvp

mcu: mcu_flash.hex
	@sh iv.sh -g2012 -o tb_mcu.vvp -s tb_mcu $(RTL) qspi_model.sv tb_mcu.sv
	sh vv.sh tb_mcu.vvp

# sw/tp_apps.h (pulse train, wave meter) at the pins. The bench takes
# TP_TRAIN_MIN_PERIOD from the header, so the documented number is the one tested.
APPS_SRCS = ../sw/crt0.S ../sw/lib/rt.c ../sw/examples/apps_demo.c
TRAIN_MIN = $(shell sed -n 's/^\#define TP_TRAIN_MIN_PERIOD \([0-9]*\)u.*/\1/p' ../sw/tp_apps.h)
WAVE_HALF = $(shell sed -n 's/^\#define TP_WAVE_MIN_HALF \([0-9]*\)u.*/\1/p' ../sw/tp_apps.h)
apps_flash.elf: pytools $(APPS_SRCS) ../sw/link.ld ../sw/tiqora.h ../sw/tp_io.h ../sw/tp_apps.h
	$(ZCC) $(CFLAGS_C) -T ../sw/link.ld -Wl,--gc-sections -o $@ $(APPS_SRCS)
apps: apps_flash.hex
	@test -n "$(TRAIN_MIN)" -a -n "$(WAVE_HALF)" || { echo "FAIL  TP_TRAIN_MIN_PERIOD or TP_WAVE_MIN_HALF not found in sw/tp_apps.h"; exit 1; }
	@sh iv.sh -g2012 -DTRAIN_MIN=$(TRAIN_MIN) -DWAVE_HALF=$(WAVE_HALF) -o tb_apps.vvp -s tb_apps $(RTL) qspi_model.sv tb_apps.sv
	sh vv.sh tb_apps.vvp

c: c_flash.hex c_ram.hex
	@sh iv.sh -g2012 -o tb_c.vvp -s tb_c $(RTL) qspi_model.sv tb_c.sv
	sh vv.sh tb_c.vvp

bridge:
	python3 ../sw/demoboard/test_tpboot.py

# The silicon bring-up ladder (sw/demoboard/tpboot.py bringup) at the pins:
# the qualification program linked for RAM, loaded through the boot ROM the
# way the demo board loads it, its transcript equal to qualify.py --expect.
QUAL_SRCS = ../sw/crt0.S ../sw/lib/rt.c ../sw/lib/tp_printf.c ../sw/examples/basys3_qualify.c
qualify_ram.elf: pytools $(QUAL_SRCS) ../sw/link_ram.ld ../sw/tiqora.h ../sw/tp_io.h ../sw/tp_apps.h
	$(ZCC) $(subst -DBAUD_DIV=8,-DBAUD_DIV=64,$(CFLAGS_C)) -DHALF_SECOND=40000u -T ../sw/link_ram.ld -Wl,--gc-sections -o $@ $(QUAL_SRCS)
demoboard: qualify_ram.hex
	python3 ../fpga/basys3/qualify.py --expect > qual_expect_ram.txt
	@sh iv.sh -g2012 -o tb_demoboard.vvp -s tb_demoboard $(RTL) qspi_model.sv tb_demoboard.sv
	sh vv.sh tb_demoboard.vvp +EXPECT=qual_expect_ram.txt

# Critical path from the real cell library, with buffering and sizing as a stand-in
# for the real flow's resizer. No wire delay: the routed report in CI is final.
LIB ?= $(HOME)/pdk/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
timing:
	cd .. && python3 syn/dont_use.py $(LIB) /tmp/tp_timing.lib && { grep '^read_verilog' syn/synth_check.ys; \
	  echo 'hierarchy -check -top tt_um_normansrule_tiqora'; \
	  echo 'synth -top tt_um_normansrule_tiqora -flatten'; \
	  echo 'dfflibmap -liberty /tmp/tp_timing.lib'; \
	  echo 'abc -D 20000 -liberty /tmp/tp_timing.lib -script +strash;dch;map,-D,20000;topo;buffer,-p;upsize,-D,20000;dnsize,-D,20000;stime,-p'; \
	} > /tmp/tp_timing.ys && yosys -q -l /tmp/tp_timing.log -s /tmp/tp_timing.ys >/dev/null && \
	  grep -E 'Delay =' /tmp/tp_timing.log | sed -E 's/.*Delay = *([0-9.]+) ps.*/worst register-to-register path: \1 ps (budget 20000 ps at 50 MHz, before wire delay)/' && \
	  grep -E 'Start-point' /tmp/tp_timing.log | sed 's/^ABC: /  /'

# Run any C program on the simulated chip: make run PROG=path/to/file.c
# Every file is named after the program, so several runs can go at once.
PROG ?= ../sw/examples/hello.c
# RUNDEFS=-DTIQORA_PERIPH_PLUS RUNRTL='$(PLUS_RTL)' runs it on a general build.
RUNDEFS ?=
RUNRTL ?= $(RTL)
RUNTAG = $(basename $(notdir $(PROG)))
run: pytools $(PROG)
	$(ZCC) $(CFLAGS_C) -T ../sw/link.ld -Wl,--gc-sections -o run_$(RUNTAG).elf ../sw/crt0.S ../sw/lib/rt.c ../sw/lib/tp_printf.c $(PROG)
	python3 ../sw/rv32e_check.py run_$(RUNTAG).elf
	$(ZOBJ) -O binary run_$(RUNTAG).elf run_$(RUNTAG).bin
	python3 -c "d=open('run_$(RUNTAG).bin','rb').read();d+=b'\0'*((-len(d))%4);print('\n'.join('%08x'%int.from_bytes(d[i:i+4],'little') for i in range(0,len(d),4)))" > run_$(RUNTAG).hex
	@iverilog -g2012 $(RUNDEFS) -o tb_run_$(RUNTAG).vvp -s tb_run $(RUNRTL) qspi_model.sv tb_run.sv > tb_run_$(RUNTAG).log 2>&1 || \
	  { echo '--- iverilog failed to build the run bench:'; grep -v 'sorry' tb_run_$(RUNTAG).log; exit 1; }
	@vvp -n tb_run_$(RUNTAG).vvp +HEX=run_$(RUNTAG).hex $(RUNARGS) | grep -v '^VCD\|readmemh'

# The official RISC-V architecture tests (riscv-arch-test, RV32E): 37 tests,
# signatures compared with the golden model's references. About 10 minutes.
act:
	test -d act/riscv-arch-test || sh act/fetch.sh
	python3 act/run_act.py

# One cocotb test on the RTL, from a clean results file: the pins-only
# timebase check that also runs at gate level (audit_mutants.py uses it).
timebase-pins: prog
	rm -f results.xml
	$(MAKE) TESTCASE=test_timebase_from_pins results.xml

# Gate-level, locally: synthesize to real sky130 cells with your Yosys and PDK,
# then run the cocotb tests on the netlist (what Tiny Tapeout's gl_test job does
# with the post-layout netlist).
PDK_ROOT ?= $(HOME)/pdk
GL_LIB = $(PDK_ROOT)/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
gl:
	cd .. && { grep '^read_verilog' syn/synth_check.ys; \
	  echo 'hierarchy -check -top tt_um_normansrule_tiqora'; \
	  echo 'synth -top tt_um_normansrule_tiqora -flatten'; \
	  echo 'dfflibmap -liberty $(GL_LIB)'; echo 'abc -liberty $(GL_LIB)'; echo 'opt_clean'; \
	  echo 'hilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO'; \
	  echo 'opt_clean'; echo 'write_verilog -noattr /tmp/tp_gl.v'; } > /tmp/tp_gl.ys && yosys -q -s /tmp/tp_gl.ys
	python3 -c "s=open('/tmp/tp_gl.v').read();m='module tt_um_normansrule_tiqora(';s=s.replace(m,m+'VPWR, VGND, ',1);i=s.index(');',s.index(m));open('gate_level_netlist.v','w').write(s[:i+2]+'\n  input VPWR;\n  input VGND;'+s[i+2:])"
	rm -rf sim_build/gl results.xml
	$(MAKE) GATES=yes PDK_ROOT=$(PDK_ROOT) COMPILE_ARGS="-g2012 -DGL_TEST -DFUNCTIONAL -DSIM -DUNIT_DELAY=#1" results.xml

# The same C self-test built with a stock GNU toolchain (sw/Makefile finds the
# prefix) instead of Zig's Clang: it must pass rv32e_check.py and print exactly
# what the Zig build prints, on the same RTL.
GNU_CROSS ?= $(firstword $(foreach p,riscv32-unknown-elf- riscv64-unknown-elf- riscv-none-elf-,$(if $(shell command -v $(p)gcc 2>/dev/null),$(p))))
GNU_ARCH  ?= -march=rv32e -mabi=ilp32e
gcc:
	@test -n "$(GNU_CROSS)" || { echo "FAIL  no GNU RISC-V compiler on PATH (install gcc-riscv64-unknown-elf)"; exit 1; }
	@$(GNU_CROSS)gcc --version | head -1
	@$(MAKE) -s run PROG=../sw/examples/c_selftest.c RUNTAG=zig > gcc_zig.txt 2>&1 || { cat gcc_zig.txt; exit 1; }
	@$(MAKE) -s run PROG=../sw/examples/c_selftest.c RUNTAG=gnu ZCC="$(GNU_CROSS)gcc $(GNU_ARCH) -nostdlib" ZOBJ=$(GNU_CROSS)objcopy > gcc_gnu.txt 2>&1 || { cat gcc_gnu.txt; exit 1; }
	@python3 -c "import sys; \
	  body=lambda f: [l for l in open(f).read().split('--- Tiqora (simulated RTL',1)[-1].split('\n')[1:] if not l.startswith(('---','tb_run'))]; \
	  z,g=body('gcc_zig.txt'),body('gcc_gnu.txt'); ok=len(z)>3 and z==g; \
	  print('  %s  GNU build passes rv32e_check' % ('ok  ' if 'all runnable on Tiqora' in open('gcc_gnu.txt').read() else 'FAIL')); \
	  print('  %s  GNU and Zig builds print the same %d lines' % ('ok  ' if ok else 'FAIL', len(z))); \
	  bad=(not ok)+('all runnable on Tiqora' not in open('gcc_gnu.txt').read()); print('2 checks, %d failures' % bad); sys.exit(1 if bad else 0)"
	@# sw/tp_apps.h's documented limits hold for GNU's code too (make apps, GNU-built).
	@rm -f apps_flash.elf apps_flash.hex
	@$(MAKE) -s apps ZCC="$(GNU_CROSS)gcc $(GNU_ARCH) -nostdlib" ZOBJ=$(GNU_CROSS)objcopy > gcc_apps.txt 2>&1; s=$$?; rm -f apps_flash.elf apps_flash.hex; \
	  if [ $$s -eq 0 ] && grep -q 'APPS TEST PASSED' gcc_apps.txt; then echo "  ok    GNU-built make apps: $$(grep -E '^[0-9]+ checks' gcc_apps.txt)"; \
	  else cat gcc_apps.txt; echo "  FAIL  GNU-built make apps"; exit 1; fi

# tp_printf, checked character for character against Python's % operator
printf:
	python3 printf_check.py
	@$(MAKE) -s run PROG=printf_cases.c > printf_out.txt 2>&1 || \
	  { echo '--- building or running the printf test failed; its output:'; grep -v 'sorry' printf_out.txt; exit 1; }
	@python3 -c "import sys; g=[l for l in open('printf_out.txt') if l.startswith('[')]; w=open('printf_expect.txt').readlines(); bad=[(a,b) for a,b in zip(g,w) if a!=b]; [print('  FAIL  got %r want %r' % (a.rstrip(), b.rstrip())) for a,b in bad]; ok=len(g)==len(w) and not bad; print('%d checks, %d failures' % (len(w), len(bad) + (len(g)!=len(w)))); sys.exit(0 if ok else 1)"

# the software SPI (sw/tp_spi.h) against a simulated W25Q128 flash
spi:
	@$(MAKE) -s run PROG=../sw/examples/spi_flash_id.c RUNARGS=+spi_flash > spi_out.txt 2>&1 || \
	  { echo '--- building or running the SPI test failed; its output:'; grep -v 'sorry' spi_out.txt; exit 1; }
	@grep -q "JEDEC ID: EF 40 18" spi_out.txt && grep -q "Winbond W25Q128 found" spi_out.txt && \
	  grep "JEDEC" spi_out.txt && echo "2 checks, 0 failures" || { cat spi_out.txt; echo "SPI TEST FAILED"; exit 1; }

# every link, image, make target and script the docs mention must exist
docs:
	cd .. && python3 docs/tools/check_docs.py
	cd .. && python3 docs/tools/build_explorer.py --check
	cd .. && python3 docs/tools/build_explorer.py --mutants
	cd .. && python3 docs/tools/progress.py --check
	cd .. && python3 docs/tools/check_site.py
	cd .. && python3 docs/tools/die_map.py --check
	cd .. && python3 docs/tools/motion.py --check
	cd .. && python3 docs/tools/routed_map.py --check
	cd .. && python3 docs/tools/routed_map.py --mutants
	cd .. && python3 docs/tools/blueprint.py --check
	cd .. && python3 docs/tools/blueprint.py --mutants
	cd .. && python3 docs/tools/tt_floorplan.py --check
	cd .. && python3 docs/tools/tt_floorplan.py --mutants
	cd .. && python3 docs/tools/review.py --check
	cd .. && python3 docs/tools/review.py --mutants
	cd .. && python3 docs/tools/vplan.py --check
	cd .. && python3 docs/tools/vplan.py --mutants
	cd .. && python3 docs/tools/uart_queue.py --check
	cd .. && python3 docs/tools/uart_queue.py --mutants
	cd .. && python3 docs/tools/filter_wave.py --check
	cd .. && python3 docs/tools/filter_wave.py --mutants
	cd .. && python3 docs/tools/period_wave.py --check
	cd .. && python3 docs/tools/period_wave.py --mutants
	cd .. && python3 docs/tools/spi_wave.py --check
	cd .. && python3 docs/tools/spi_wave.py --mutants
	cd .. && python3 docs/tools/pwm_wave.py --check
	cd .. && python3 docs/tools/pwm_wave.py --mutants
	cd .. && python3 docs/tools/wdog_wave.py --check
	cd .. && python3 docs/tools/wdog_wave.py --mutants
	cd .. && python3 docs/tools/latency_wave.py --check
	cd .. && python3 docs/tools/latency_wave.py --mutants
	cd .. && python3 docs/tools/spectrum.py --check
	cd .. && python3 docs/tools/hero.py --check
	cd .. && python3 docs/tools/hero.py --mutants
	cd .. && python3 docs/tools/datasheet.py --check
	cd .. && python3 docs/tools/datasheet.py --mutants
	cd .. && python3 docs/tools/schematic.py --check
	cd .. && python3 docs/tools/schematic.py --mutants
	cd .. && python3 docs/tools/cards.py --check
	cd .. && python3 docs/tools/cards.py --mutants
	cd .. && python3 docs/tools/site_lint.py
	cd .. && python3 docs/tools/site_lint.py --mutants
	cd .. && python3 docs/tools/adder_schematic.py --check
	cd .. && python3 docs/tools/adder_schematic.py --mutants

# The blueprint sheet (docs/images/blueprint.svg, docs/site/blueprint.html):
# drawn from the atlas, checked against it, mutants, and the page in a real
# browser (needs node and playwright; a missing one fails, it is not skipped).
blueprint:
	cd .. && python3 docs/tools/blueprint.py --check
	cd .. && python3 docs/tools/blueprint.py --mutants
	cd .. && node docs/tools/blueprint_page_test.js "$$PWD/docs/site/blueprint.html"

# The design-review deck (docs/site/review.html, from docs/review.json): its
# claims checked against their sources, mutants, and the deck in a real browser
# (needs node and playwright; a missing one fails, it is not skipped).
review:
	cd .. && python3 docs/tools/review.py --check
	cd .. && python3 docs/tools/review.py --mutants
	cd .. && node docs/tools/review_page_test.js "$$PWD/docs/site/review.html"

# the explorer site: atlas against the RTL (needs Yosys), tours against a fresh
# simulation, then the site itself
explorer:
	@if command -v yosys > /dev/null; then cd .. && python3 docs/tools/atlas.py --check; else echo "explorer: yosys not found, atlas check skipped"; fi
	cd .. && python3 docs/tools/traces.py --check
	cd .. && python3 docs/tools/schematic.py --check-sim
	cd .. && python3 docs/tools/adder_schematic.py --check-sim
	cd .. && python3 docs/tools/check_site.py

# The README's "minimal program", compiled VERBATIM from README.md, run on the
# real top level from flash and from RAM, with the promised behaviour checked
# at the pins (one 8-tick pulse on uo_out[0], uo_out[7] toggled, the greeting).
# ONE_SECOND is shortened so the simulation is quick; nothing else changes.
README_CF = $(CFLAGS_C) -I../sw -DONE_SECOND=20000u
# The hex files end in a newline: Verilator 5.020's $readmemh drops a last
# word that has none (found by coverage.py; Icarus reads it).
readme: pytools
	python3 readme_check.py extract ../README.md readme_example.c
	$(ZCC) $(README_CF) -T ../sw/link.ld -Wl,--gc-sections -o readme_flash.elf ../sw/crt0.S ../sw/lib/rt.c readme_example.c
	$(ZCC) $(README_CF) -T ../sw/link_ram.ld -Wl,--gc-sections -o readme_ram.elf ../sw/crt0.S ../sw/lib/rt.c readme_example.c
	python3 ../sw/rv32e_check.py readme_flash.elf readme_ram.elf
	$(ZOBJ) -O binary readme_flash.elf readme_flash.bin && $(ZOBJ) -O binary readme_ram.elf readme_ram.bin
	python3 -c "d=open('readme_flash.bin','rb').read();d+=b'\\0'*((-len(d))%4);open('readme_flash.hex','w').write('\\n'.join('%08x'%int.from_bytes(d[i:i+4],'little') for i in range(0,len(d),4))+'\\n')"
	python3 -c "d=open('readme_ram.bin','rb').read();open('readme_ram.bytes','w').write('\\n'.join('%02x'%b for b in d)+'\\n')"
	@iverilog -g2012 -o tb_run_readme.vvp -s tb_run $(RTL) qspi_model.sv tb_run.sv > tb_run_readme.log 2>&1 || { grep -v sorry tb_run_readme.log; exit 1; }
	vvp -n tb_run_readme.vvp +HEX=readme_flash.hex +DIV=434 > readme_flash.txt
	vvp -n tb_run_readme.vvp +RAMHEX=readme_ram.bytes +DIV=434 > readme_ram.txt
	python3 readme_check.py verify readme_flash.txt readme_ram.txt

# Deadline-to-software latency, for deadlines on all 8 register-rotation phases.
# The trigger PIN is exact (tb_soc); the CPU resumes within one 8-clock
# rotation window, because every instruction starts on phase 0. The bound
# documented in the README is checked here: 10 to 17 clocks.
latency:
	@$(MAKE) -s run PROG=../sw/examples/wake_latency.c > latency_out.txt 2>&1 || { cat latency_out.txt; exit 1; }
	@python3 -c "import re,sys; m=re.search(r'min (\\d+), max (\\d+)', open('latency_out.txt').read()); lo,hi=int(m.group(1)),int(m.group(2)); print('wake latency %d..%d clocks (documented bound 10..17)' % (lo,hi)); ok = (lo, hi) == (10, 17); print('1 checks, %d failures' % (not ok)); sys.exit(0 if ok else 1)"
	@python3 ../docs/tools/latency_wave.py --extract latency_out.txt latency_trace.txt
	@cmp latency_trace.txt ../docs/images/latency_trace.txt || { echo "*** the per-deadline latencies moved: cp test/latency_trace.txt docs/images/ and run python3 docs/tools/latency_wave.py"; exit 1; }

# Speed, as the README and the datasheet quote it: clocks per instruction of the
# two benchmarks, counted by tb_run's +PROFILE on the RTL. A change that makes the
# core faster or slower fails here until the documented numbers are re-measured.
CPI_ALU    = 18.32
CPI_KERNEL = 40.30
cpi:
	@$(MAKE) -s run PROG=../sw/examples/bench_alu.c RUNARGS=+PROFILE > cpi_alu.txt 2>&1 || { cat cpi_alu.txt; exit 1; }
	@$(MAKE) -s run PROG=../sw/examples/bench_kernel.c RUNARGS=+PROFILE > cpi_kernel.txt 2>&1 || { cat cpi_kernel.txt; exit 1; }
	@python3 -c "import re,sys; r=[(n,f,w,re.search(r'= ([0-9.]+) clocks per instruction', open(f).read())) for n,f,w in (('bench_alu','cpi_alu.txt','$(CPI_ALU)'),('bench_kernel','cpi_kernel.txt','$(CPI_KERNEL)'))]; ok=[m is not None and m.group(1)==w for n,f,w,m in r]; [print(('  ok    ' if o else '  FAIL  ')+'%s: %s clocks per instruction (documented %s)' % (n, m.group(1) if m else 'no profile line', w)) for o,(n,f,w,m) in zip(ok,r)]; print('%d checks, %d failures' % (len(ok), ok.count(False))); sys.exit(0 if all(ok) else 1)"

# The instruction cache of the general builds (tp_icache in src/bus/tp_bus.sv): code
# rewritten in PSRAM while cached runs fresh, two functions that share cache
# indexes are told apart (plain tile build and the PERIPH_PLUS build), and
# bench_kernel on the general build runs at its documented speed with the
# same checksum as the tile.
CPI_KERNEL_GENERAL = 29.35
icache:
	@$(MAKE) -s run PROG=../sw/examples/icache_check.c RUNARGS=+MAXCLK=400000 > icache_tile.txt 2>&1 || { cat icache_tile.txt; exit 1; }
	@$(MAKE) -s run PROG=../sw/examples/icache_check.c RUNARGS=+MAXCLK=400000 RUNDEFS=-DTIQORA_PERIPH_PLUS 'RUNRTL=$$(PLUS_RTL)' > icache_gen.txt 2>&1 || { cat icache_gen.txt; exit 1; }
	@$(MAKE) -s run PROG=../sw/examples/bench_kernel.c RUNARGS=+PROFILE RUNDEFS=-DTIQORA_PERIPH_PLUS 'RUNRTL=$$(PLUS_RTL)' > icache_cpi.txt 2>&1 || { cat icache_cpi.txt; exit 1; }
	@python3 -c "import re,sys; t=open('icache_tile.txt').read(); g=open('icache_gen.txt').read(); c=open('icache_cpi.txt').read(); m=re.search(r'= ([0-9.]+) clocks per instruction', c); ok=['icache: alias 12 before 3 after 5 ok' in t, 'icache: alias 12 before 3 after 5 ok' in g, m is not None and m.group(1)=='$(CPI_KERNEL_GENERAL)', 'f47da72d fe70922f' in c]; [print(('  ok    ' if o else '  FAIL  ')+n) for o,n in zip(ok,['tile build: aliased and rewritten code runs correctly','general build: aliased and rewritten code runs correctly (tags, invalidation)','general build: bench_kernel %s clocks per instruction (documented $(CPI_KERNEL_GENERAL); the tile: $(CPI_KERNEL))' % (m.group(1) if m else '?'),'general build: bench_kernel checksum f47da72d fe70922f, as the tile'])]; print('%d checks, %d failures' % (len(ok), ok.count(False))); sys.exit(0 if all(ok) else 1)"

# Time steps (TADJ) neither skip nor repeat a deadline: forward past an armed
# deadline fires it once; backward behind a fired one does not refire it;
# backward before one delays it. Pulses counted at the pins.
adjust:
	@$(MAKE) -s run PROG=../sw/examples/adjust_cross.c > adjust_out.txt 2>&1 || { cat adjust_out.txt; exit 1; }
	@grep -E "^(A|C):" adjust_out.txt; grep "pins:" adjust_out.txt
	@python3 -c "import re,sys; t=open('adjust_out.txt').read(); m=re.search(r'TRIG0 pulses=(\\d+).*TRIG1 pulses=(\\d+)', t); a,c=int(m.group(1)),int(m.group(2)); ok=[a==1 and 'still armed after the step: 0' in t, c==1, 'adjust done' in t]; [print(('  ok    ' if o else '  FAIL  ')+n) for o,n in zip(ok,['forward step past an armed deadline fires it AT the step, exactly once (no skip, no repeat)','backward step before a deadline delays it and it fires exactly once','program ran to completion'])]; print('%d checks, %d failures' % (len(ok), ok.count(False))); sys.exit(0 if all(ok) else 1)"

# The explorer's guided tours, recorded from this RTL: sw/mktour.py's program run
# from the flash model at the pins, every narrated step checked, one trace line
# per clock written to tour_trace.txt for docs/tools/traces.py.
tour:
	python3 ../sw/mktour.py tour.hex > /dev/null
	@iverilog -g2012 -o tb_tour.vvp -s tb_tour $(RTL) qspi_model.sv tb_tour.sv > tb_tour.log 2>&1 || { grep -v sorry tb_tour.log; exit 1; }
	vvp -n tb_tour.vvp +TRACE=tour_trace.txt +PROBE=schematic_probe.txt +APROBE=adder_probe.txt +ECALL=$$(python3 ../sw/mktour.py --ecall) > tour_out.txt; s=$$?; cat tour_out.txt; [ $$s -eq 0 ] && grep -q "TOUR TRACE PASSED" tour_out.txt

# Formal proofs (Yosys SAT, k-induction) that the timing unit's speed rewrites change
# nothing: the timebase's carry look-ahead and the comparator's stored deadline - 1
# against the plain versions they replaced, every input sequence from reset.
# Needs a native Yosys, so it is not part of `sim` (CI's test job has none).
equiv:
	cd .. && yosys -q -s syn/timebase_equiv.ys > /dev/null && echo "timebase look-ahead: proven equivalent"
	cd .. && yosys -q -s syn/compare_equiv.ys > /dev/null && echo "comparator deadline - 1: proven equivalent"
	cd .. && yosys -q -s syn/unit_select_equiv.ys > /dev/null && echo "late operand select: proven equivalent"
	cd .. && yosys -q -s syn/core_adv_equiv.ys > /dev/null && echo "core fetch-address select from a flip-flop: proven equivalent"
	cd .. && yosys -q -s syn/regfile_read_equiv.ys > /dev/null && echo "register-file read ports with drivers: proven equivalent"

# Formal proofs (syn/formal/): an armed deadline is never missed, a pin never
# rises without a cause, a pulse is exactly PW wide, in free run the pin rises on
# exactly the programmed tick across the 2^32 wrap, a pin edge is captured a
# constant 3 clocks later, the event queue keeps every
# event in order or flags overflow, and the rotating register file returns what
# was written. Then the UART's 8N1 framing, the QSPI bus at its pins (no bus
# fight, the right command, address and dummy clocks, streamed fetches never
# misaligned), TWAIT leaving on its exact tick, and the CPU/GPU/TPU modes (byte
# lanes, multiply-accumulate, mode switch). Unbounded: k-induction with
# yosys-smtbmc + z3, or Yosys's SAT temporal induction.
formal:
	cd .. && sh syn/formal/run.sh

# Break the timing unit, capture, event queue, register file, UART, QSPI bus, TWAIT,
# modes and the reset of the output pins 47 ways;
# every break must make `make formal` fail.
formal-mutants:
	cd .. && python3 syn/formal/mutants.py

# The timing unit (src/sync/*.sv) and its reference model are shared, byte for byte, between Tiqora and
# Tiqora-Serial. docs/shared_timing.sha256 is identical in both repositories;
# editing one copy without updating both manifests fails here.
shared:
	cd .. && sha256sum -c --quiet docs/shared_timing.sha256 && echo "shared timing unit: $$(wc -l < docs/shared_timing.sha256) files match the manifest"
	cd .. && sha256sum -c --quiet docs/shared_flow.sha256 && echo "shared tape-out flow: $$(wc -l < docs/shared_flow.sha256) files match the manifest"

# The timing unit against a Python reference model (sync_model.py), every
# output compared on every clock: 60,000 random clocks of pins, Xpulse
# instructions and register accesses, in three configurations (Tiqora,
# Tiqora-Serial, and a small stress build that overflows its queue often).
# The timing unit inside the whole chip, driven by the CPU's Xpulse
# instructions in four end-to-end benches, replayed clock for clock through
# the reference model (sync_tap.sv). Tiqora-Serial runs the same model on
# traces from its UART host port, so both chips meet one statement of the unit.
TAPS = xpulse mcu wake soc
syncdiff: prog mcu_flash.hex
	@for t in $(TAPS); do \
	  iverilog -g2012 -DSYNC_TAP -o tb_$${t}_tap.vvp -s tb_$$t $(RTL) qspi_model.sv sync_tap.sv tb_$$t.sv || exit 1; \
	  vvp -n tb_$${t}_tap.vvp +SYNCTAP=tap_$$t.txt > tap_$$t.log 2>&1 || { cat tap_$$t.log; exit 1; }; \
	done
	python3 sync_model.py --taps $(foreach t,$(TAPS),tap_$(t).txt)

# Line and toggle coverage of the RTL under src/ from the self-checking
# benches, rebuilt with Verilator (test/coverage.py). Each bench must also pass
# there, or print what it prints under Icarus. The floors are the measured
# totals (Verilator 5.020, 2026-11-26): a change that stops a bench reaching
# code fails here. Lines left unrun are listed in coverage_report.txt and
# explained in docs/TESTING.md.
COV_BENCHES = unit soc isa stress wrap unmapped xpulse boot wake c mcu reset bridge printf spi readme latency adjust modes filter-tile filter-modes uartq-tile uartq-modes period-tile period-modes tour
coverage:
	python3 coverage.py --min-line 99.0 --min-toggle 83.5 $(COV_BENCHES)

audit-mutants:
	python3 audit_mutants.py

# Board qualification (fpga/basys3/qualify.py): the checker against a
# simulated board, good and broken, then basys3_qualify.c on the whole
# simulated board, driven the way the checker drives a real one.
basys3-qualify:
	$(MAKE) -C ../fpga/basys3 --no-print-directory qualify-selftest sim-qualify

syncref:
	python3 sync_model.py --suite
