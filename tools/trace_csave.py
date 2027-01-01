# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dynamic trace of the CSAVE tape-write path.

Repro: boot, type a line, CSAVE "T", then single-step and log everything
from the first entry into the byte writer $BE12.  Goal: find the branch
that never exits.
"""
import base64, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dragon.machine import DragonMachine

HERE = os.path.join(os.path.dirname(__file__), "..")
rom = base64.b64decode(open(os.path.join(HERE, "roms/d32.rom.b64")).read())

m = DragonMachine(rom)
m.run_frames(120)
m.type_line("10 PRINT 9\r")
m.type_line("CSAVE {2}T{2}\r")
m.run_frames(5)

log = []
in_writer = 0
steps = 0
traced = 0
seen_7c = {}
while traced < 400 and steps < 3_000_000:
    pc = m.cpu.pc
    if 0xBE00 <= pc <= 0xBE80:
        in_writer += 1
        if in_writer == 1:
            print("first entry to $BE12 region: PC=$%04X frame=%d" % (pc, m.frames))
        if traced < 400:
            d = m.cpu.__dict__
            log.append((pc, m.cpu.x, m.cpu.y, m.cpu.a, m.cpu.b, m.cpu.u, m.cpu.s,
                        m.ram[0x7C], m.ram[0x7D], (m.ram[0x7E] << 8) | m.ram[0x7F]))
            traced += 1
    elif in_writer:
        print("left writer at step %d to PC=$%04X" % (steps, pc))
        break
    m.step()
    steps += 1

print("steps=%d frames=%d writer-steps=%d traced=%d" % (steps, m.frames, in_writer, traced))
print("7C..7F: BLKTYP=%02X DBLEN=%02X DBADR=%04X" %
      (m.ram[0x7C], m.ram[0x7D], (m.ram[0x7E] << 8) | m.ram[0x7F]))
prev = None
for pc, x, y, a, b, u, s, t, dl, da in log:
    line = "PC=$%04X X=$%04X Y=$%04X A=%02X B=%02X U=$%04X S=$%04X 7C=%02X 7D=%02X 7E7F=%04X" \
        % (pc, x, y, a, b, u, s, t, dl, da)
    if prev is not None:
        from m6809.core import CPU6809
    print(line)
    prev = pc
