# Makefile — build C for Tiqora with a stock RISC-V toolchain.
#
# RV32E means 16 registers, which is what fits on the tile. There is no M
# extension, no compressed extension and no control and status registers
# (CSRs), so keep -march exactly as it is.

# Toolchain: GNU by default. `make TOOLCHAIN=zig` uses the Clang inside the
# ziglang pip package instead (pip install ziglang) — no cross-compiler to
# install, and it is what the repository's own tests use.
TOOLCHAIN ?= gnu
ifeq ($(TOOLCHAIN),zig)
CC       = python3 -m ziglang cc -target riscv32-freestanding-none -mcpu=generic_rv32+e-i
OBJCOPY  = python3 -m ziglang objcopy
OBJDUMP  = true
ARCH     = -mabi=ilp32e
else
# The first GNU RISC-V prefix on PATH. Any of them builds RV32E with the -march
# below; Ubuntu and Debian package riscv64-unknown-elf-, xPack ships riscv-none-elf-.
CROSS   ?= $(firstword $(foreach p,riscv32-unknown-elf- riscv64-unknown-elf- riscv-none-elf-,$(if $(shell command -v $(p)gcc 2>/dev/null),$(p))))
ifeq ($(CROSS),)
$(error no GNU RISC-V compiler found (riscv32-unknown-elf-gcc, riscv64-unknown-elf-gcc or riscv-none-elf-gcc); install one, set CROSS=..., or use TOOLCHAIN=zig)
endif
CC       = $(CROSS)gcc
OBJCOPY  = $(CROSS)objcopy
OBJDUMP  = $(CROSS)objdump
ARCH     = -march=rv32e -mabi=ilp32e
endif
CFLAGS   = $(ARCH) -Os -g -fno-unwind-tables -fno-asynchronous-unwind-tables -ffreestanding -nostdlib -fno-builtin \
           -Wall -Wextra -ffunction-sections -fdata-sections
LDFLAGS  = $(ARCH) -nostdlib -T $(LDSCRIPT) -Wl,--gc-sections

# `make`          program for flash (put camera_sync.bin in flash with the TT flasher)
# `make RAM=1`    program for RAM   (send it with: python3 tpload.py -p PORT camera_sync.bin)
SRCS     = crt0.S lib/rt.c camera_sync.c
TARGET   = camera_sync
ifeq ($(RAM),1)
LDSCRIPT = link_ram.ld
else
LDSCRIPT = link.ld
endif

all: $(TARGET).bin $(TARGET).lst

$(TARGET).elf: $(SRCS) $(LDSCRIPT) tiqora.h tp_io.h
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $(SRCS)
	python3 rv32e_check.py $@

$(TARGET).bin: $(TARGET).elf
	$(OBJCOPY) -O binary $< $@

$(TARGET).lst: $(TARGET).elf
	$(OBJDUMP) -d -S $< > $@

# the simulator wants one 32-bit hex word per line
$(TARGET).hex: $(TARGET).bin
	python3 -c "import sys;d=open('$<','rb').read();d+=b'\0'*((-len(d))%4);\
print('\n'.join('%08x'%int.from_bytes(d[i:i+4],'little') for i in range(0,len(d),4)))" > $@

# `make demoboard`  the bring-up ladder's program for a Tiny Tapeout demo board:
# basys3_qualify.c linked for RAM, at 4.17 MHz and 9600 baud (the boot ROM's
# divider, 434, unchanged). Then, on the board (sw/demoboard/tpboot.py):
#     mpremote cp demoboard/tpboot.py :tpboot.py
#     mpremote cp qualify_demoboard.bin :qualify.bin
#     mpremote exec "import tpboot; tpboot.bringup('qualify.bin')"
DEMO_SRCS = crt0.S lib/rt.c lib/tp_printf.c examples/basys3_qualify.c
DEMO_DEFS ?= -DTP_DEMOBOARD -DTP_CLK_HZ=4166400u -DTP_BAUD=9600u
qualify_demoboard.elf: $(DEMO_SRCS) link_ram.ld tiqora.h tp_io.h tp_apps.h
	$(CC) $(CFLAGS) $(DEMO_DEFS) -nostdlib -T link_ram.ld -Wl,--gc-sections -o $@ $(DEMO_SRCS)
	python3 rv32e_check.py $@
demoboard: qualify_demoboard.elf
	$(OBJCOPY) -O binary $< qualify_demoboard.bin
	@echo "qualify_demoboard.bin built, for tpboot.bringup()"

clean:
	rm -f *.elf *.bin *.lst *.hex

.PHONY: all clean
