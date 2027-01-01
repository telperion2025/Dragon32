#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Trace-driven 6809 ROM disassembler [C technique, S4 law].

Never hand-decode: drive the from-scratch m6809 core on a bare ROM bus
and let it find exact instruction boundaries; mnemonics come from the
vendored MC6809 opcode data table.

Usage: python3 tools/rom_disasm.py START END [romfile]
Addresses are 16-bit; the ROM is mapped at $8000 (Dragon 32 16K ROM).
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from m6809.core import CPU6809
from MC6809.components.MC6809data.MC6809_op_data import OP_DATA

ROM_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "roms", "d32.rom")


def build_opcode_table():
    table = {}
    for group, info in OP_DATA.items():
        for mnem, mdata in info.get("mnemonic", {}).items():
            for opcode, opdata in mdata.get("ops", {}).items():
                table.setdefault(opcode, (mnem, opdata.get("addr_mode", "?")))
    return table


class BareRomBus:
    """Reads ROM at $8000-$FFFF (mirror law), 0 elsewhere; writes lost."""

    def __init__(self, rom):
        self.rom = bytes(rom)

    def read(self, addr):
        addr &= 0xFFFF
        if addr >= 0x8000:
            return self.rom[(addr - 0x8000) & 0x3FFF]
        return 0x00

    def write(self, addr, value):
        pass


def disasm_range(rom, start, end):
    table = build_opcode_table()
    bus = BareRomBus(rom)
    cpu = CPU6809(bus=bus)
    cpu.reset()
    out = []
    pc = start
    guard = 0
    while pc < end and guard < 10000:
        guard += 1
        cpu.pc = pc
        opcode = bus.read(pc)
        if opcode == 0x10:
            key = 0x1000 | bus.read(pc + 1)
        elif opcode == 0x11:
            key = 0x1100 | bus.read(pc + 1)
        else:
            key = opcode
        mnem = table.get(key, ("?", "?"))[0]
        cpu.step()
        nxt = cpu.pc
        nbytes = (nxt - pc) & 0xFFFF
        if nbytes == 0 or nbytes > 8:
            nbytes = 1 if nbytes == 0 else 8
        raw = " ".join("%02X" % bus.read(pc + i) for i in range(min(nbytes, 5)))
        out.append("%04X: %-14s %s" % (pc, raw, mnem))
        pc = (pc + nbytes) & 0xFFFF
    return out


def main():
    start = int(sys.argv[1], 16)
    end = int(sys.argv[2], 16)
    rompath = sys.argv[3] if len(sys.argv) > 3 else ROM_DEFAULT
    rom = open(rompath, "rb").read()
    for line in disasm_range(rom, start, end):
        print(line)


if __name__ == "__main__":
    main()
