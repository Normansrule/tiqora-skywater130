#!/usr/bin/env python3
"""mkrandisa.py — a random RV32E program and the answers it must produce.

    python3 sw/mkrandisa.py SEED HEX EXPECT

Writes HEX (the program, one word per line, run from the flash model) and
EXPECT (slot, value, label lines, the format tb_isa.sv reads). Prints the
seed and the counts.

The program is random but always terminates: every branch and jump goes
forward. It sets x1..x14 to random values, fills a 128-byte scratch area in
the QSPI RAM, runs a random mix of every RV32E integer instruction (ALU,
shifts, compares, LUI/AUIPC, byte/half/word loads and stores, all six
branches, JAL, JALR), then stores every register and the whole scratch area
into result slots and halts with ECALL. Most result-producing instructions
are followed by a store of their destination register into a slot of its
own (a trace), so a wrong value is seen even when a later instruction
overwrites it.

The expected values do NOT come from the generator's intent. A small
instruction-set simulator below decodes the binary words exactly as the
RISC-V spec defines them and executes them, so a wrong encoder, a wrong
decoder in the core and a wrong datapath all show up as a mismatch. It
shares no code with the RTL.

x15 holds the RAM base (0x1000_0000) throughout and is never a destination.
"""
import random
import sys

from mkprog import R, I, S, B, U, J, OPC_OPIMM, OPC_OP, OPC_LOAD, OPC_STORE, \
    OPC_BRANCH, OPC_LUI, OPC_AUIPC, OPC_JAL, OPC_JALR, OPC_SYSTEM

M = 0xFFFFFFFF
RAM = 0x1000_0000
BASE = 15                 # x15 = RAM base, never written after the first LUI
SCRATCH = 0x400           # scratch area: RAM + 0x400 .. + 0x47F
SCRATCH_WORDS = 32
NRAND = 300               # random instructions per program
TRACE0 = 48               # first trace slot (after 16 registers + 32 scratch words)
TRACE_MAX = 200           # trace slots end below the scratch area (word 256)
FLASH_WORDS = 1024        # flash model size in tb_isa.sv


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


# ------------------------------------------------------------------ ISS

def run(words, ram, max_steps=100000):
    """Execute from address 0 until ECALL. ram: dict byte address -> byte."""
    x = [0] * 16
    pc = 0
    for _ in range(max_steps):
        w = words[pc >> 2]
        op, rd, f3 = w & 0x7F, (w >> 7) & 0x1F, (w >> 12) & 7
        rs1, rs2, f7 = (w >> 15) & 0x1F, (w >> 20) & 0x1F, w >> 25
        used = [rd] if op in (OPC_LUI, OPC_AUIPC, OPC_JAL) else [rd, rs1]
        if op in (OPC_STORE, OPC_BRANCH):
            used = [rs1]
        if op in (OPC_OP, OPC_STORE, OPC_BRANCH):
            used.append(rs2)
        assert all(r < 16 for r in used), f"not RV32E at {pc:#x}: {w:08x}"
        a = x[rs1] if rs1 in used else 0
        b = x[rs2] if op in (OPC_OP, OPC_STORE, OPC_BRANCH) else 0
        imm_i = sx(w >> 20, 12)
        imm_s = sx(((w >> 25) << 5) | ((w >> 7) & 0x1F), 12)
        imm_b = sx(((w >> 31) << 12) | (((w >> 7) & 1) << 11) | (((w >> 25) & 0x3F) << 5) | (((w >> 8) & 0xF) << 1), 13)
        imm_j = sx(((w >> 31) << 20) | (((w >> 12) & 0xFF) << 12) | (((w >> 20) & 1) << 11) | (((w >> 21) & 0x3FF) << 1), 21)
        nxt = (pc + 4) & M
        res = None
        if op == OPC_LUI:
            res = w & 0xFFFFF000
        elif op == OPC_AUIPC:
            res = (pc + (w & 0xFFFFF000)) & M
        elif op == OPC_JAL:
            res, nxt = (pc + 4) & M, (pc + imm_j) & M
        elif op == OPC_JALR:
            res, nxt = (pc + 4) & M, (a + imm_i) & M & ~1
        elif op == OPC_BRANCH:
            sa, sb_ = sx(a, 32), sx(b, 32)
            take = {0: a == b, 1: a != b, 4: sa < sb_, 5: sa >= sb_, 6: a < b, 7: a >= b}[f3]
            if take:
                nxt = (pc + imm_b) & M
        elif op in (OPC_OP, OPC_OPIMM):
            v = b if op == OPC_OP else imm_i & M
            sh = v & 0x1F
            alt = op == OPC_OP and f7 == 0x20 or op == OPC_OPIMM and f3 == 5 and (w >> 30) & 1
            if f3 == 0:
                res = (a - v) if (op == OPC_OP and alt) else (a + v)
            elif f3 == 1:
                res = a << sh
            elif f3 == 2:
                res = int(sx(a, 32) < sx(v, 32))
            elif f3 == 3:
                res = int(a < (v & M))
            elif f3 == 4:
                res = a ^ v
            elif f3 == 5:
                res = (sx(a, 32) >> sh) if alt else (a >> sh)
            elif f3 == 6:
                res = a | v
            else:
                res = a & v
            res &= M
        elif op == OPC_LOAD:
            ad = (a + imm_i) & M
            n = {0: 1, 1: 2, 2: 4, 4: 1, 5: 2}[f3]
            v = sum(ram.get(ad + k, 0) << (8 * k) for k in range(n))
            res = sx(v, 8 * n) & M if f3 in (0, 1) else v
        elif op == OPC_STORE:
            ad = (a + imm_s) & M
            for k in range({0: 1, 1: 2, 2: 4}[f3]):
                ram[ad + k] = (b >> (8 * k)) & 0xFF
        elif op == OPC_SYSTEM:
            return x, ram
        else:
            raise AssertionError(f"unexpected opcode {op:#x} at {pc:#x}")
        if res is not None and rd:
            x[rd] = res & M
        pc = nxt
    raise AssertionError("program did not halt")


# ------------------------------------------------------------ generator

def generate(seed):
    rnd = random.Random(seed)
    prog = []

    def reg():
        return rnd.randint(1, 14)

    def dst():
        return 0 if rnd.random() < 0.05 else reg()      # sometimes x0: must stay 0

    def val32():
        k = rnd.random()
        if k < 0.15:
            return rnd.choice([0, 1, 0x7FFFFFFF, 0x80000000, M, 0xFFFF, 0x8000, 0x80])
        return rnd.getrandbits(32)

    prog.append(U(OPC_LUI, BASE, RAM >> 12))
    for r in range(1, 15):                              # x_r = random 32-bit value
        v = val32()
        hi, lo = (v + 0x800) >> 12, sx(v, 12)
        prog.append(U(OPC_LUI, r, hi & 0xFFFFF))
        prog.append(I(OPC_OPIMM, 0, r, r, lo))
    for k in range(SCRATCH_WORDS):                      # scratch = register values
        prog.append(S(OPC_STORE, 2, BASE, reg(), SCRATCH + 4 * k))

    body = []        # entries: word, or ("br", f3, rs1, rs2, skip), ("jal", rd, skip), ("jalr", rd, tmp, skip)
    alu_r = [(0, 0), (0, 0x20), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (5, 0x20), (6, 0), (7, 0)]
    ntrace = 0

    def trace(rd):
        nonlocal ntrace
        if ntrace < TRACE_MAX and rnd.random() < 0.6:
            body.append(S(OPC_STORE, 2, BASE, rd, 4 * (TRACE0 + ntrace)))
            ntrace += 1

    nrand = 0
    while nrand < NRAND:
        nrand += 1
        k = rnd.random()
        if k < 0.30:
            f3, f7 = rnd.choice(alu_r)
            rd = dst()
            body.append(R(OPC_OP, f3, f7, rd, reg(), reg()))
            trace(rd)
        elif k < 0.50:
            f3 = rnd.choice([0, 2, 3, 4, 6, 7, 1, 5, 5])
            if f3 == 1:
                imm = rnd.randint(0, 31)
            elif f3 == 5:
                imm = rnd.randint(0, 31) | (0x400 if rnd.random() < 0.5 else 0)
            else:
                imm = rnd.choice([rnd.randint(-2048, 2047), -1, 0, 2047, -2048])
            rd = dst()
            body.append(I(OPC_OPIMM, f3, rd, reg(), imm))
            trace(rd)
        elif k < 0.55:
            rd = dst()
            body.append(U(rnd.choice([OPC_LUI, OPC_AUIPC]), rd, rnd.getrandbits(20)))
            trace(rd)
        elif k < 0.68:
            f3 = rnd.choice([0, 1, 2, 4, 5])
            n = {0: 1, 4: 1, 1: 2, 5: 2, 2: 4}[f3]
            off = SCRATCH + n * rnd.randrange(4 * SCRATCH_WORDS // n)
            rd = dst()
            body.append(I(OPC_LOAD, f3, rd, BASE, off))
            trace(rd)
        elif k < 0.80:
            f3 = rnd.choice([0, 1, 2])
            n = {0: 1, 1: 2, 2: 4}[f3]
            off = SCRATCH + n * rnd.randrange(4 * SCRATCH_WORDS // n)
            body.append(S(OPC_STORE, f3, BASE, reg(), off))
        elif k < 0.92:
            a = reg()
            b = a if rnd.random() < 0.2 else reg()      # equal operands sometimes
            body.append(("br", rnd.choice([0, 1, 4, 5, 6, 7]), a, b, rnd.randint(0, 3)))
        elif k < 0.96:
            body.append(("jal", dst(), rnd.randint(0, 3)))
        else:
            body.append(("jalr", dst(), reg(), rnd.randint(0, 3)))

    # resolve control flow: offsets in words, always forward, never past the body
    out = []
    for e in body:
        if isinstance(e, int):
            out.append([e])
        elif e[0] == "br":
            out.append([("br",) + e[1:]])
        elif e[0] == "jal":
            out.append([("jal",) + e[1:]])
        else:  # jalr: AUIPC tmp, 0 ; JALR rd, tmp, 8 + 4*skip
            out.append([U(OPC_AUIPC, e[2], 0), ("jalr", e[1], e[2], e[3])])
    flat = [w for grp in out for w in grp]
    start = len(prog)
    end = start + len(flat)                             # first word after the body
    for i, w in enumerate(flat):
        pc_i = start + i
        if isinstance(w, int):
            prog.append(w)
            continue
        skip = min(w[-1], end - pc_i - 1)               # land at most on `end`
        tgt = pc_i + skip + 1
        if tgt < end and not isinstance(flat[tgt - start], int) and flat[tgt - start][0] == "jalr":
            skip -= 1                                   # land on its AUIPC, never on the JALR alone
        if w[0] == "br":
            prog.append(B(OPC_BRANCH, w[1], w[2], w[3], 4 * (skip + 1)))
        elif w[0] == "jal":
            prog.append(J(OPC_JAL, w[1], 4 * (skip + 1)))
        else:
            # the AUIPC is the word before: target = auipc_pc + 8 + 4*skip
            prog.append(I(OPC_JALR, 0, w[1], w[2], 8 + 4 * skip))

    expect = []
    slot = 0
    for r in range(0, 16):                              # every register, x0 included
        prog.append(S(OPC_STORE, 2, BASE, r, 4 * slot))
        expect.append((slot, r, f"x{r}"))
        slot += 1
    for k in range(SCRATCH_WORDS):
        prog.append(I(OPC_LOAD, 2, 1, BASE, SCRATCH + 4 * k))
        prog.append(S(OPC_STORE, 2, BASE, 1, 4 * slot))
        expect.append((slot, ("mem", k), f"scratch_word_{k}"))
        slot += 1
    prog.append(I(OPC_SYSTEM, 0, 0, 0, 0))
    assert len(prog) <= FLASH_WORDS, f"program too long for the flash model: {len(prog)} words"

    x, ram = run(prog, {})
    # replay to get register values at the moment they were dumped: the dump
    # loop reuses x1, so take registers from a run stopped before the dump.
    xs, ram_s = run(prog[:end] + [I(OPC_SYSTEM, 0, 0, 0, 0)], {})
    final = []
    for s, what, label in expect:
        if isinstance(what, int):
            v = xs[what]
        else:
            ad = RAM + SCRATCH + 4 * what[1]
            v = sum(ram_s.get(ad + b, 0) << (8 * b) for b in range(4))
        final.append((s, v, label))
    for t in range(ntrace):
        ad = RAM + 4 * (TRACE0 + t)
        v = sum(ram.get(ad + b, 0) << (8 * b) for b in range(4))
        # a skipped trace stays 0 (the RAM model starts zeroed): checked too
        final.append((TRACE0 + t, v, f"trace_{t}" if ad in ram else f"trace_{t}_skipped"))
    # the full run must agree on every dumped slot (the dump itself is code too)
    for s, v, label in final:
        got = sum(ram.get(RAM + 4 * s + b, 0) << (8 * b) for b in range(4))
        assert got == v, f"model self-check: slot {s} {label}"
    return prog, final, ntrace


def main():
    seed, hexf, expf = int(sys.argv[1]), sys.argv[2], sys.argv[3]
    prog, expect, ntrace = generate(seed)
    with open(hexf, "w") as f:
        f.writelines("%08x\n" % (w & M) for w in prog)
    with open(expf, "w") as f:
        f.writelines("%d %08x %s\n" % (s, v, label) for s, v, label in expect)
    print(f"random program seed {seed}: {len(prog)} words, {NRAND} random instructions, {len(expect)} checked results "
          f"({sum('skipped' not in l for _, _, l in expect[48:])} of {ntrace} traces reached)")


if __name__ == "__main__":
    main()
