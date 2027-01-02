# fpga/basys3/Makefile — Tiqora on a Digilent Basys 3 (Artix-7 XC7A35T)
#
#   make sim            simulate the whole board design (four runs, ~6 min)
#   make image          build the program baked into the emulated flash (flash.mem)
#   make bit            build the bitstream with Vivado (WebPACK is free for this part)
#   make prog           program the board over USB with Vivado
#   make resources      Yosys synthesis for Xilinx 7-series: LUT / FF / BRAM count
#   make bit-open       bitstream without Vivado: Yosys + nextpnr-xilinx + prjxray (build/open)
#   make netlist        C self-test on the synthesized netlist, board pins only (~10 min)
#   make record         the demo run again, recorded by rec_basys3.sv for docs/tools/fpga_media.py
#   make sim-qualify    the board qualification program, driven as qualify.py drives a real board
#   make qualify-selftest  qualify.py against a simulated board, good and broken (no hardware)
#   make bit-open-qualify  the qualification bitstream, open flow (build/qualify)
#   make netlist-qualify   the qualification program on the synthesized netlist, board pins only
#
#   PROG=../../sw/examples/basys3_demo.c   the program for `make image`
#   PMOD=1                                 use the real QSPI Pmod on JA instead of the emulator
SHELL := /bin/bash
.SHELLFLAGS := -o pipefail -ec    # a failing vvp fails make, even behind | grep
ROOT   = ../..
SRC    = $(ROOT)/src
# The FPGA build includes the CPU / GPU / TPU modes (src/accel, TIQORA_MODES).
DEFS   = -DTIQORA_MODES
RTL    = $(SRC)/tp_pkg.sv $(SRC)/accel/tp_simd.sv $(SRC)/accel/tp_mac.sv $(SRC)/tp_drive.sv $(SRC)/core/tp_nregfile.sv $(SRC)/core/tp_ncore.sv \
         $(SRC)/sync/sync_timebase.sv $(SRC)/sync/sync_capture.sv $(SRC)/sync/sync_event_fifo.sv \
         $(SRC)/sync/sync_compare.sv $(SRC)/sync/sync_unit.sv $(SRC)/periph/tp_uart.sv \
         $(SRC)/periph/tp_periph.sv $(SRC)/boot/tp_bootrom.sv $(SRC)/bus/tp_bus.sv \
         $(SRC)/bus/qspi_ctrl.sv $(SRC)/tp_soc.sv $(SRC)/tt_um_normansrule_tiqora.sv
FPGA   = ../qspi_emu.sv basys3_top.sv
PROG  ?= $(ROOT)/sw/examples/basys3_demo.c
PMOD  ?= 0

ZIG_CACHE = $(CURDIR)/.zig-cache-fpga/$$$$          # per process: parallel builds never collide
ZCC  = rm -rf $(ZIG_CACHE) && ZIG_GLOBAL_CACHE_DIR=$(ZIG_CACHE) ZIG_LOCAL_CACHE_DIR=$(ZIG_CACHE) \
       python3 -m ziglang cc -target riscv32-freestanding-none -mcpu=generic_rv32+e-i -mabi=ilp32e
ZOBJ = python3 -m ziglang objcopy
CF   = -Os -g -fno-unwind-tables -fno-asynchronous-unwind-tables -ffreestanding -nostdlib \
       -fno-builtin -ffunction-sections -fdata-sections -Wall -Wextra
LIBS = $(ROOT)/sw/crt0.S $(ROOT)/sw/lib/rt.c $(ROOT)/sw/lib/tp_printf.c
TOBYTES = python3 -c "import sys; d=open(sys.argv[1],'rb').read(); assert len(d)<=32768, 'image larger than the 32 KiB flash'; d+=b'\\xff'*(32768-len(d)); open(sys.argv[2],'w').write('\n'.join('%02x'%b for b in d)+'\n')"
TOWORDS = python3 -c "import sys; d=open(sys.argv[1],'rb').read(); d+=b'\0'*((-len(d))%4); open(sys.argv[2],'w').write('\n'.join('%08x'%int.from_bytes(d[i:i+4],'little') for i in range(0,len(d),4))+'\n')"

.PHONY: sim-modes netlist-modes sim image bit prog resources clean bit-open netlist record \
        sim-qualify qualify-selftest bit-open-qualify netlist-qualify
image:
	$(ZCC) $(CF) -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o flash.elf $(LIBS) $(PROG)
	python3 $(ROOT)/sw/rv32e_check.py --modes flash.elf
	$(ZOBJ) -O binary flash.elf flash.bin && $(TOBYTES) flash.bin flash.mem
	@echo "flash.mem: $$(stat -c %s flash.bin) bytes of program, padded to 32 KiB, baked into the bitstream by make bit"

sim:
	@sh $(ROOT)/test/iv.sh -g2012 $(DEFS) -o tb_basys3.vvp -s tb_basys3 $(RTL) $(FPGA) tb_basys3.sv
	$(ZCC) $(CF) -DBAUD_DIV=8 -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o sim.elf $(LIBS) $(ROOT)/sw/examples/c_selftest.c
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOBYTES) sim.bin sim_flash.mem
	vvp -n tb_basys3.vvp +MODE=selftest | grep -v "^VCD\|readmemh"
	$(ZCC) $(CF) -DBAUD_DIV=8 -T $(ROOT)/sw/link_ram.ld -Wl,--gc-sections -o sim.elf $(LIBS) $(ROOT)/sw/examples/c_selftest.c
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOWORDS) sim.bin sim_ram.hex && : > empty.bin && $(TOBYTES) empty.bin sim_flash.mem
	vvp -n tb_basys3.vvp +MODE=boot | grep -v "^VCD\|readmemh"
	$(ZCC) $(CF) -DBAUD_DIV=8 -DHALF_SECOND=40000u -DDEBOUNCE=200u -T $(ROOT)/sw/link.ld -Wl,--gc-sections \
	    -o sim.elf $(LIBS) $(ROOT)/sw/examples/basys3_demo.c
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOBYTES) sim.bin sim_flash.mem
	vvp -n tb_basys3.vvp +MODE=demo | grep -v "^VCD\|readmemh"
	$(MAKE) --no-print-directory sim-modes
	$(MAKE) --no-print-directory sim-qualify

# the demo run of `make sim`, with rec_basys3.sv writing down what the board shows
record:
	@sh $(ROOT)/test/iv.sh -g2012 $(DEFS) -o rec_basys3.vvp -s tb_basys3 -s rec_basys3 $(RTL) $(FPGA) tb_basys3.sv rec_basys3.sv
	$(ZCC) $(CF) -DBAUD_DIV=8 -DHALF_SECOND=40000u -DDEBOUNCE=200u -T $(ROOT)/sw/link.ld -Wl,--gc-sections \
	    -o sim.elf $(LIBS) $(ROOT)/sw/examples/basys3_demo.c
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOBYTES) sim.bin sim_flash.mem
	vvp -n rec_basys3.vvp +MODE=demo +REC=$(ROOT)/docs/fpga/basys3_demo.rec | grep -v "^VCD\|readmemh"

# CPU -> GPU -> TPU -> CPU demo alone (sw/examples/modes_demo.c), checked at
# the pins and again against sw/modes_model.py
sim-modes:
	@sh $(ROOT)/test/iv.sh -g2012 $(DEFS) -o tb_basys3.vvp -s tb_basys3 $(RTL) $(FPGA) tb_basys3.sv
	$(ZCC) $(CF) -DBAUD_DIV=8 -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o sim.elf $(LIBS) $(ROOT)/sw/examples/modes_demo.c
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOBYTES) sim.bin sim_flash.mem
	vvp -n tb_basys3.vvp +MODE=modes | grep -v "^VCD\|readmemh"
	python3 $(ROOT)/sw/check_modes_demo.py modes_uart.txt

# basys3_qualify.c driven the way qualify.py drives the board; the 'q'
# transcript must equal qualify.py's QUAL_EXPECT, character for character.
sim-qualify:
	@sh $(ROOT)/test/iv.sh -g2012 $(DEFS) -o tb_basys3.vvp -s tb_basys3 $(RTL) $(FPGA) tb_basys3.sv
	$(ZCC) $(CF) -DBAUD_DIV=8 -DHALF_SECOND=40000u -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o sim.elf $(LIBS) $(ROOT)/sw/examples/basys3_qualify.c
	python3 $(ROOT)/sw/rv32e_check.py --modes sim.elf
	$(ZOBJ) -O binary sim.elf sim.bin && $(TOBYTES) sim.bin sim_flash.mem
	python3 qualify.py --expect > qual_expect.txt
	vvp -n tb_basys3.vvp +MODE=qualify +EXPECT=qual_expect.txt | grep -v "^VCD\|readmemh"

qualify-selftest:
	python3 qualify.py --selftest

# The qualification bitstream: basys3_qualify.c at the real baud rate in the
# emulated flash, through the same open flow as bit-open.
bit-open-qualify:
	mkdir -p build/qualify
	$(ZCC) $(CF) -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o build/qualify/qualify.elf $(LIBS) $(ROOT)/sw/examples/basys3_qualify.c
	python3 $(ROOT)/sw/rv32e_check.py --modes build/qualify/qualify.elf
	$(ZOBJ) -O binary build/qualify/qualify.elf build/qualify/qualify.bin && $(TOBYTES) build/qualify/qualify.bin build/qualify/flash.mem
	$(MAKE) --no-print-directory bit-open OPEN_DIR=build/qualify OPEN_MEM=build/qualify/flash.mem OPEN_BIT=tiqora_basys3_qualify.bit

bit: flash.mem
	vivado -mode batch -nojournal -nolog -source build.tcl -tclargs $(PMOD)
flash.mem:
	$(MAKE) image

prog:
	vivado -mode batch -nojournal -nolog -source program.tcl

resources:
	@echo 'read_verilog -sv -DSYNTHESIS $(DEFS) $(RTL) $(FPGA)' > /tmp/tp_xc7.ys
	@echo 'synth_xilinx -family xc7 -top basys3_top -flatten' >> /tmp/tp_xc7.ys
	@echo 'stat' >> /tmp/tp_xc7.ys
	yosys -q -l /tmp/tp_xc7.log -s /tmp/tp_xc7.ys >/dev/null; \
	  python3 resources.py /tmp/tp_xc7.log

clean:
	rm -rf *.vvp *.elf *.bin modes_uart.txt qual_expect.txt sim_flash.mem sim_ram.hex .zig-cache-fpga build

# ---- open-source flow (no Vivado) ----------------------------------------
# Tool locations; the defaults assume everything is on PATH or next to this file.
# CHIPDB: nextpnr-xilinx chip database for xc7a35tcpg236-1. PRJXRAY: a checkout
# with build/tools/xc7frames2bit built. UNISIMS: Xilinx's simulation models
# (RAMB18E1, RAMB36E1, glbl) from github.com/Xilinx/XilinxUnisimLibrary.
YOSYS      ?= yosys
NEXTPNR    ?= nextpnr-xilinx
CHIPDB     ?= xc7a35t.bin
PRJXRAY    ?= prjxray
PRJXRAY_DB ?= $(PRJXRAY)/database/artix7
# FASM_PYTHON: a Python that has prjxray's fasm package (pip install fasm)
FASM_PYTHON ?= python3
UNISIMS    ?= XilinxUnisimLibrary/verilog/src
YSHARE      = $(shell $(YOSYS)-config --datdir)
PART        = xc7a35tcpg236-1
CLK50_NS    = 20.000
CLK50_MHZ   = $(shell python3 -c 'print("%.2f" % (1000/$(CLK50_NS)))')
ABS         = $(abspath $(RTL) $(FPGA))

OPEN_DIR ?= build/open
OPEN_MEM ?= flash.mem
OPEN_BIT ?= tiqora_basys3.bit
bit-open: flash.mem
	mkdir -p $(OPEN_DIR)
	{ echo 'read_verilog -sv -DSYNTHESIS $(DEFS) $(ABS)'; cat open/map.ys; echo 'tee -o utilization.txt stat'; echo 'write_json basys3.json'; } > $(OPEN_DIR)/bit.ys
	[ "$(OPEN_MEM)" = "$(OPEN_DIR)/flash.mem" ] || cp $(OPEN_MEM) $(OPEN_DIR)/flash.mem
	cd $(OPEN_DIR) && $(YOSYS) -q -l synth.log bit.ys > /dev/null
	@# nextpnr-xilinx ignores create_generated_clock (Vivado's clk50 line in
	@# basys3.xdc), so the open flow gets clk50 as a plain 20 ns clock on its net.
	{ cat basys3.xdc; echo 'create_clock -period $(CLK50_NS) -name clk50 [get_nets clk50]'; } > $(OPEN_DIR)/open.xdc
	$(NEXTPNR) --chipdb $(CHIPDB) --xdc $(OPEN_DIR)/open.xdc --json $(OPEN_DIR)/basys3.json --fasm $(OPEN_DIR)/basys3.fasm --seed 1 -l $(OPEN_DIR)/pnr.log
	$(FASM_PYTHON) $(PRJXRAY)/utils/fasm2frames.py --db-root $(PRJXRAY_DB) --part $(PART) --sparse $(OPEN_DIR)/basys3.fasm $(OPEN_DIR)/basys3.frames
	$(PRJXRAY)/build/tools/xc7frames2bit --part_file $(PRJXRAY_DB)/$(PART)/part.yaml --part_name $(PART) \
	    --frm_file $(OPEN_DIR)/basys3.frames --output_file $(OPEN_DIR)/$(OPEN_BIT)
	@grep "Max frequency for clock *'clk50'" $(OPEN_DIR)/pnr.log | tail -1 | tee $(OPEN_DIR)/fmax.txt
	@grep -q "PASS at $(CLK50_MHZ) MHz" $(OPEN_DIR)/fmax.txt || { echo "FAIL  clk50 was not checked at $(CLK50_MHZ) MHz"; exit 1; }
	@sha256sum $(OPEN_DIR)/$(OPEN_BIT) | tee $(OPEN_DIR)/$(OPEN_BIT).sha256
	@echo "$(OPEN_DIR)/$(OPEN_BIT): open-source flow, not Vivado sign-off"

# The same synthesis as bit-open, but with the C self-test in flash; the
# netlist is simulated with only the board pins visible (tb_pins.sv).
netlist:
	mkdir -p build/netlist
	$(ZCC) $(CF) -DBAUD_DIV=8 -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o build/netlist/st.elf $(LIBS) $(ROOT)/sw/examples/c_selftest.c
	$(ZOBJ) -O binary build/netlist/st.elf build/netlist/st.bin && $(TOBYTES) build/netlist/st.bin build/netlist/flash.mem
	{ echo 'read_verilog -sv -DSYNTHESIS $(DEFS) $(ABS)'; cat open/map.ys; echo 'write_verilog -noattr netlist.v'; } > build/netlist/sim.ys
	cd build/netlist && $(YOSYS) -q -l synth.log sim.ys > /dev/null
	python3 open/xfix.py build/netlist/netlist.v build/netlist/netlist_hw.v
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_sim.v build/netlist/cells_sim.v RAMB18E1 RAMB36E1
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_xtra.v build/netlist/cells_xtra.v RAMB18E1 RAMB36E1
	@sh $(ROOT)/test/iv.sh -g2012 -o build/netlist/gls.vvp -s tb_pins -s glbl open/tb_pins.sv build/netlist/netlist_hw.v \
	    build/netlist/cells_sim.v build/netlist/cells_xtra.v $(UNISIMS)/unisims/RAMB18E1.v $(UNISIMS)/unisims/RAMB36E1.v $(UNISIMS)/glbl.v
	vvp -n build/netlist/gls.vvp

# The board qualification program on the same netlist, at the board pins,
# driven the way qualify.py drives a real board (open/tb_pins_qualify.sv).
netlist-qualify:
	mkdir -p build/netlist_qualify
	$(ZCC) $(CF) -DBAUD_DIV=8 -DHALF_SECOND=40000u -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o build/netlist_qualify/q.elf $(LIBS) $(ROOT)/sw/examples/basys3_qualify.c
	python3 $(ROOT)/sw/rv32e_check.py --modes build/netlist_qualify/q.elf
	$(ZOBJ) -O binary build/netlist_qualify/q.elf build/netlist_qualify/q.bin && $(TOBYTES) build/netlist_qualify/q.bin build/netlist_qualify/flash.mem
	python3 qualify.py --expect > build/netlist_qualify/expect.txt
	{ echo 'read_verilog -sv -DSYNTHESIS $(DEFS) $(ABS)'; cat open/map.ys; echo 'write_verilog -noattr netlist.v'; } > build/netlist_qualify/sim.ys
	cd build/netlist_qualify && $(YOSYS) -q -l synth.log sim.ys > /dev/null
	python3 open/xfix.py build/netlist_qualify/netlist.v build/netlist_qualify/netlist_hw.v
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_sim.v build/netlist_qualify/cells_sim.v RAMB18E1 RAMB36E1
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_xtra.v build/netlist_qualify/cells_xtra.v RAMB18E1 RAMB36E1
	@sh $(ROOT)/test/iv.sh -g2012 -o build/netlist_qualify/gls.vvp -s tb_pins_qualify -s glbl open/tb_pins_qualify.sv build/netlist_qualify/netlist_hw.v \
	    build/netlist_qualify/cells_sim.v build/netlist_qualify/cells_xtra.v $(UNISIMS)/unisims/RAMB18E1.v $(UNISIMS)/unisims/RAMB36E1.v $(UNISIMS)/glbl.v
	vvp -n build/netlist_qualify/gls.vvp +EXPECT=build/netlist_qualify/expect.txt

# The CPU -> GPU -> TPU -> CPU demo on the same netlist, at the board pins.
# The expected transcript comes from sw/modes_model.py, not from the RTL.
netlist-modes:
	mkdir -p build/netlist_modes
	$(ZCC) $(CF) -DBAUD_DIV=8 -T $(ROOT)/sw/link.ld -Wl,--gc-sections -o build/netlist_modes/md.elf $(LIBS) $(ROOT)/sw/examples/modes_demo.c
	python3 $(ROOT)/sw/rv32e_check.py --modes build/netlist_modes/md.elf
	$(ZOBJ) -O binary build/netlist_modes/md.elf build/netlist_modes/md.bin && $(TOBYTES) build/netlist_modes/md.bin build/netlist_modes/flash.mem
	python3 -c "import sys; sys.path.insert(0, '$(ROOT)/sw'); import check_modes_demo as c; open('build/netlist_modes/expect.txt', 'w').write(chr(10).join(c.expected()) + chr(10))"
	{ echo 'read_verilog -sv -DSYNTHESIS $(DEFS) $(ABS)'; cat open/map.ys; echo 'write_verilog -noattr netlist.v'; } > build/netlist_modes/sim.ys
	cd build/netlist_modes && $(YOSYS) -q -l synth.log sim.ys > /dev/null
	python3 open/xfix.py build/netlist_modes/netlist.v build/netlist_modes/netlist_hw.v
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_sim.v build/netlist_modes/cells_sim.v RAMB18E1 RAMB36E1
	python3 open/strip_cells.py $(YSHARE)/xilinx/cells_xtra.v build/netlist_modes/cells_xtra.v RAMB18E1 RAMB36E1
	@sh $(ROOT)/test/iv.sh -g2012 -o build/netlist_modes/gls.vvp -s tb_pins -s glbl open/tb_pins.sv build/netlist_modes/netlist_hw.v \
	    build/netlist_modes/cells_sim.v build/netlist_modes/cells_xtra.v $(UNISIMS)/unisims/RAMB18E1.v $(UNISIMS)/unisims/RAMB36E1.v $(UNISIMS)/glbl.v
	vvp -n build/netlist_modes/gls.vvp +EXPECT=build/netlist_modes/expect.txt

