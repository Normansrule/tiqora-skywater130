#!/usr/bin/env python3
"""mkperiphgl.py — build test/periph_gl.hex, the watchdog, PWM and SPI program for
the sky130-macro-periph target's lockstep bench and its gate-level check (G7),
and test/periph_gl_expect.txt, what its register read-backs must be.

    python3 sw/mkperiphgl.py OUT.hex [seed]     (default seed 1)

writes OUT.hex and, beside it, OUT_expect.txt (test/Makefile prog builds
test/periph_gl.hex and test/periph_gl_expect.txt).

The same story as sw/examples/periph_e2e.c (make -C test periph), shortened
to fit the lockstep bench's clock budget, and assembled here in Python
because the harden job has no C compiler. It boots three times; PSRAM
(outside the chip, kept across the watchdog's resets) holds the stage:

  boot 1  PWM: directed cases (two channels, a mid-period update, duty 0 and
          full, both channels on one pin, prescaler 8, a one-tick period),
          then random steps from sw/mkperiph.py's generator. SPI: one byte
          in each of the four modes at divider 1 (SCK on uo_out[2], MOSI on
          uo_out[3], MISO from ui_in[6], which the bench drives at random;
          each received byte stored to RAM, where lockstep sees it on the
          QSPI pins), then SPI off. Watchdog: start
          it with TO 0 (2,048 clocks), check EN and TO are locked, kick it in
          time four times, then starve it with a channel running and a
          pattern on the GPIO pins. It resets the chip.
  boot 2  FIRED set, EN clear, TO 15. Clear FIRED, start it, kick with a
          wrong key: it resets the chip at once.
  boot 3  FIRED set again; clear it and halt (ECALL: the HALT pin).

No channel is ever routed to pin 5 and pin 5 always keeps its function
(HALT), because the bench waits on that pin; UART TX (pin 4) keeps its
function too, as in sw/mkperiph.py.

The bench (test/tb_targets.sv with TB_PERIPH) checks every PSRAM slot named
in periph_gl_expect.txt in the macro's and the reference's RAM, and writes a
trace of the reference's peripheral stores and the macro's pins that
sw/periph_model.py replays (test/Makefile runs it after the bench).

periph_gl_expect.txt lines (hexadecimal numbers):
    slot <n> <value> <label>     PSRAM word n must equal value
    bites <count> 0 bites        watchdog resets the run must contain
"""
import os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mkprog import I, B, add, addi, lui, sw, lw, bne, jal, ecall, TIME, TWAIT, OPC_OPIMM, OPC_BRANCH
import mkperiph

PER = 14                         # x14 = 0x3000_0000, the peripheral registers
RAM = 15                         # x15 = 0x1000_0000, PSRAM
STAGE_SLOT = 100                 # PSRAM word that carries the stage across resets
KEY = 0xA5

WDOG_CTRL, WDOG_KICK, PWM_CTRL, PWM0, PWM1 = 0x24, 0x28, 0x2C, 0x30, 0x34
GPIO_OUT, GPIO_SEL = 0x00, 0x08
SPI_CTRL, SPI_DATA = 0x38, 0x3C
KEEP = 0x30                      # GPIO_SEL bits always set: UART TX and HALT
PINS = [0, 1, 2, 3, 6, 7]        # where a channel may go (not 4, not 5)


def andi(rd, rs1, imm):  return I(OPC_OPIMM, 7, rd, rs1, imm)
def beq(rs1, rs2, imm):  return B(OPC_BRANCH, 0, rs1, rs2, imm)
def blt(rs1, rs2, imm):  return B(OPC_BRANCH, 4, rs1, rs2, imm)


class Asm:
    def __init__(self):
        self.words, self.labels, self.fix = [], {}, []
        self.expect = []

    def emit(self, w):
        self.words.append(w & 0xFFFFFFFF)

    def label(self, name):
        self.labels[name] = 4 * len(self.words)

    def branch(self, enc, rs1, rs2, name):
        self.fix.append((len(self.words), enc, rs1, rs2, name))
        self.emit(0)

    def li(self, rd, v):
        v &= 0xFFFFFFFF
        lo = v & 0xFFF
        lo = lo - 0x1000 if lo >= 0x800 else lo
        hi = ((v - lo) >> 12) & 0xFFFFF
        if hi:
            self.emit(lui(rd, hi))
            if lo:
                self.emit(addi(rd, rd, lo))
        else:
            self.emit(addi(rd, 0, lo))

    def store_reg(self, off, v):
        """store the constant v to the peripheral register at off"""
        self.li(1, v)
        self.emit(sw(1, PER, off))

    def wait(self, clocks):
        """TWAIT until clocks timebase ticks (one per clock) from now"""
        self.emit(TIME(5))
        self.li(6, clocks)
        self.emit(add(5, 5, 6))
        self.emit(TWAIT(5))

    def save(self, reg, slot, value, label):
        """store reg to PSRAM slot; the bench checks it equals value"""
        self.emit(sw(reg, RAM, 4 * slot))
        self.expect.append((slot, value & 0xFFFFFFFF, label))

    def readback(self, off, slot, value, label):
        self.emit(lw(2, PER, off))
        self.save(2, slot, value, label)

    def resolve(self):
        for i, enc, rs1, rs2, name in self.fix:
            self.words[i] = enc(rs1, rs2, self.labels[name] - 4 * i) & 0xFFFFFFFF


def build(seed):
    r = random.Random(seed)
    a = Asm()
    a.emit(lui(PER, 0x30000))
    a.emit(lui(RAM, 0x10000))
    a.emit(lw(3, PER, WDOG_CTRL))
    a.emit(andi(4, 3, 2))                         # FIRED?
    a.branch(bne, 4, 0, "fired")

    # ---- boot 1 --------------------------------------------------------
    a.save(3, 0, 0xF0, "WDOG_CTRL at power-up: off, TO 15")
    a.readback(SPI_CTRL, 10, 0x03, "SPI_CTRL at power-up: divider 3, mode 0, not on the pins")
    a.emit(sw(0, RAM, 4 * STAGE_SLOT))
    # 1. two channels, on pins 0 and 1
    a.store_reg(GPIO_OUT, 0x00)
    a.store_reg(GPIO_SEL, KEEP | 0x03)
    a.store_reg(PWM0, (3 << 16) | 9)
    a.store_reg(PWM1, (4 << 16) | 4)
    a.store_reg(PWM_CTRL, (0x8 | 0) << 8 | (0x8 | 1) << 12 | 3)
    a.wait(200)
    a.readback(PWM_CTRL, 1, 0x9803, "PWM_CTRL reads back")
    a.readback(PWM0, 2, 0x00030009, "PWM0 reads back")
    a.readback(PWM1, 3, 0x00040004, "PWM1 reads back")
    # 2. new values mid-period wait for the period to end
    a.store_reg(PWM0, (7 << 16) | 9)
    a.wait(100)
    a.store_reg(PWM0, (1 << 16) | 2)
    a.wait(100)
    # 3. always low, always high
    a.store_reg(PWM0, (0 << 16) | 7)
    a.store_reg(PWM1, (100 << 16) | 7)
    a.wait(100)
    # 4. both channels on pin 2: channel 0 wins
    a.store_reg(PWM0, (2 << 16) | 5)
    a.store_reg(PWM_CTRL, (0x8 | 2) << 8 | (0x8 | 2) << 12 | 3)
    a.store_reg(GPIO_SEL, KEEP | 0x04)
    a.wait(100)
    # 5. pin 2 back to GPIO: GPIO_OUT shows, the channel does not
    a.store_reg(GPIO_OUT, 0x04)
    a.store_reg(GPIO_SEL, KEEP)
    a.wait(50)
    # 6. a tick of 8 clocks, channels on pins 6 and 7
    a.store_reg(GPIO_SEL, KEEP | 0xC0)
    a.store_reg(PWM_CTRL, (0x8 | 6) << 8 | (0x8 | 7) << 12 | 3 << 4 | 3)
    a.wait(500)
    # 7. channel 1 off and on again
    a.store_reg(PWM_CTRL, (0x8 | 6) << 8 | (0x8 | 7) << 12 | 3 << 4 | 1)
    a.wait(60)
    a.store_reg(PWM_CTRL, (0x8 | 6) << 8 | (0x8 | 7) << 12 | 3 << 4 | 3)
    a.wait(100)
    # 8. a period of one tick
    a.store_reg(PWM_CTRL, (0x8 | 6) << 8 | (0x8 | 7) << 12 | 3)
    a.store_reg(PWM0, 0)
    a.store_reg(PWM1, (1 << 16) | 0)
    a.wait(80)
    # random steps (sw/mkperiph.py's generator, pins 4 and 5 kept)
    nrand = 14
    for _ in range(nrand):
        p0, p1, ctrl, gpio, sel, wait = mkperiph.step(r, pins=PINS, keep=KEEP)
        a.store_reg(PWM0, p0)
        a.store_reg(PWM1, p1)
        a.store_reg(PWM_CTRL, ctrl)
        a.store_reg(GPIO_OUT, gpio)
        a.store_reg(GPIO_SEL, sel)
        a.wait(40 + wait % 900)
    a.store_reg(PWM_CTRL, 0)
    # SPI: one byte in each mode; MISO is whatever the bench drives on ui_in[6]
    a.store_reg(GPIO_OUT, 0x40)                   # a chip select on pin 6, high
    a.store_reg(GPIO_SEL, KEEP | 0x0C)            # SCK and MOSI pins show their function
    for mode in range(4):
        ctrl = 1 | (mode >> 1) << 8 | (mode & 1) << 9 | 1 << 10 | 2 << 12 | 3 << 16 | 6 << 20
        a.store_reg(SPI_CTRL, ctrl)
        if mode == 3:
            a.readback(SPI_CTRL, 11, ctrl, "SPI_CTRL reads back mode 3, divider 1, pins")
        a.store_reg(GPIO_OUT, 0x00)
        a.store_reg(SPI_DATA, 0x5A + 0x13 * mode)
        a.label("spi_wait%d" % mode)
        a.emit(lw(2, PER, SPI_DATA))
        a.branch(blt, 2, 0, "spi_wait%d" % mode)  # BUSY is bit 31
        a.emit(sw(2, RAM, 4 * (20 + mode)))       # the byte read: lockstep sees it go to RAM
        a.store_reg(GPIO_OUT, 0x40)
    a.store_reg(SPI_CTRL, 0x03)                   # off the pins
    a.store_reg(GPIO_SEL, 0xFF)
    # watchdog: TO 0, locked, kicked in time, then starved
    a.store_reg(WDOG_CTRL, 0x01)                  # TO 0, EN
    a.store_reg(WDOG_CTRL, 0x00)                  # neither stops it nor changes TO
    a.readback(WDOG_CTRL, 4, 0x01, "WDOG_CTRL locked: EN 1, TO 0")
    for i in range(4):
        a.wait(700 + 200 * i)                     # up to 1,300 of the 2,048 clocks
        a.store_reg(WDOG_KICK, KEY)
    a.li(1, 1)
    a.emit(sw(1, RAM, 4 * STAGE_SLOT))
    # a pattern on the pins and a channel running, both for the reset to clear
    a.store_reg(PWM0, (3 << 16) | 6)
    a.store_reg(PWM_CTRL, (0x8 | 0) << 8 | 1)
    a.store_reg(GPIO_OUT, 0xA5 & ~0x20)
    a.store_reg(GPIO_SEL, KEEP | 0x01)
    a.label("starve")
    a.branch(lambda rs1, rs2, imm: jal(0, imm), 0, 0, "starve")

    # ---- boots 2 and 3 -------------------------------------------------
    a.label("fired")
    a.emit(lw(4, RAM, 4 * STAGE_SLOT))
    a.emit(addi(1, 0, 1))
    a.branch(bne, 4, 1, "boot3")
    a.save(3, 5, 0xF2, "WDOG_CTRL after the starved watchdog: FIRED, off, TO 15")
    a.store_reg(WDOG_CTRL, 0xF2)                  # clear FIRED, keep TO 15
    a.readback(WDOG_CTRL, 6, 0xF0, "WDOG_CTRL after clearing FIRED")
    a.li(1, 2)
    a.emit(sw(1, RAM, 4 * STAGE_SLOT))
    a.store_reg(WDOG_CTRL, 0xF1)                  # start, TO 15
    a.store_reg(WDOG_KICK, 0x5A)                  # not the key: reset at once
    a.label("spin")
    a.branch(lambda rs1, rs2, imm: jal(0, imm), 0, 0, "spin")

    a.label("boot3")
    a.save(3, 7, 0xF2, "WDOG_CTRL after the wrong key: FIRED, off, TO 15")
    a.save(4, 8, 2, "the stage survived both resets in RAM")
    a.store_reg(WDOG_CTRL, 0xF2)
    a.readback(WDOG_CTRL, 9, 0xF0, "WDOG_CTRL after clearing FIRED again")
    a.emit(ecall())
    a.resolve()
    return a


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "test", "periph_gl.hex")
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    a = build(seed)
    with open(out, "w") as f:
        for w in a.words:
            f.write("%08x\n" % w)
    with open(os.path.splitext(out)[0] + "_expect.txt", "w") as f:
        for n, v, label in a.expect:
            f.write("slot %x %08x %s\n" % (n, v, label.replace(" ", "_")))
        f.write("bites 2 0 bites\n")
    print("mkperiphgl: seed %d, %d instructions, %d result slots, 2 watchdog resets"
          % (seed, len(a.words), len(a.expect)))


if __name__ == "__main__":
    main()
