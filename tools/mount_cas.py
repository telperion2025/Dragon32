#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S4 demo: mount a .cas image and load it through the ROM's own
tape routines (synthesis via the ROM writer, playback via the ROM
reader).  Default target: Sorcerer Of Claymorgue Castle.

  python3 tools/mount_cas.py ["CLOADM-name"] [chunk-count]

Runs the machine until the tape is exhausted and prints the final
screen (for the full Sorcerer load that is the adventure engine's
"DO YOU HAVE LOWERCASE?" prompt).
"""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dragon.cassette import parse_blocks, blocks_to_events_via_rom, TapeIn
from dragon.machine import DragonMachine

ROM = base64.b64decode(open(os.path.join(
    os.path.dirname(__file__), "..", "roms", "d32.rom.b64")).read())
CAS = os.path.join(os.path.dirname(__file__), "..", "resources",
                  "Cassette_games",
                  "Sorcerer Of Claymorgue Castle "
                  "(1983)(Adventure International UK)[!].cas")

name = sys.argv[1] if len(sys.argv) > 1 else "ADVENT"
nchunks = int(sys.argv[2]) if len(sys.argv) > 2 else None

blocks = parse_blocks(open(CAS, "rb").read())
if nchunks:
    blocks = blocks[:nchunks]
st = time.time()
syn = blocks_to_events_via_rom(blocks, ROM)
print(f"synthesized {len(syn[0]):,} events in {time.time()-st:.0f}s")

m = DragonMachine(ROM)
m.run_frames(120)
tin = TapeIn(syn)
tin.attach(m)
m.type_line("CLOADM {2}%s{2}\r" % name)
while m.cpu.cycles < syn[0][-1] + 10_000_000:
    m.run_frames(100)
print("=== SCREEN ===")
for line in m.screen_text():
    if line:
        print("|", line)
