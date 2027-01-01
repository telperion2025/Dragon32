# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""CLOAD round trip: play a captured CSAVE stream back through the
ROM's own read routines and LIST the result."""
import base64, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dragon.cassette import TapeOut, TapeIn
from dragon.machine import DragonMachine

ROM = base64.b64decode(open(os.path.join(os.path.dirname(__file__), "..", "roms/d32.rom.b64")).read())

# --- machine A: CSAVE capture
a = DragonMachine(ROM)
tape = TapeOut(); tape.attach(a)
a.run_frames(120)
a.type_line("10 PRINT 9\r")
a.type_line("CSAVE {2}T{2}\r")
a.run_frames(320)
tape.detach()
assert a.screen_string().rstrip().endswith("OK"), a.screen_string()[-100:]

# --- machine B: CLOAD playback
b = DragonMachine(ROM)
b.run_frames(120)
b.type_line("NEW\r")
tin = TapeIn(tape.events)
tin.attach(b)
b.type_line("CLOAD\r")
# play the whole tape: the capture spanned ~275 frames; give it margin
for _ in range(60):
    b.run_frames(10)
    scr = b.screen_string()
    if "OK" in scr.splitlines()[-1:] and len(scr.splitlines()[-1].strip()) == 2:
        break
tin.detach()
print("=== screen after CLOAD ===")
print(b.screen_string()[:400])
b.type_line("LIST\r")
b.run_frames(60)
print("=== after LIST ===")
print(b.screen_string()[:400])
