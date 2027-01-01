#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: headless instruction tracer for OUR from-scratch core.

Prints one line per executed instruction in the same format as the
vendored oracle trace (tools of the DragonPy harness) and close
enough to XRoar's `-trace` PC lines to diff directly:

    8000| a=.. b=.. cc=.. dp=.. x=.. y=.. u=.. s=..

XRoar conformance flow (S7 law):
  1. `xroar -machine dragon32 -extbas roms/d32.rom -timeout 1 -trace`
     on a machine with XRoar installed (Andrew's Mac).
  2. `python3 tools/trace_ours.py N > ours.txt` anywhere.
  3. `python3 tools/compare_trace.py` diffs the two PC streams.

Never imports the vendored DragonPy package: this is the dragon/
machine layer + m6809 core only (house doctrine).

Usage: python3 tools/trace_ours.py [N] [--rom PATH]
N defaults to 500 instructions.  The ROM defaults to the committed
base64 D32 image (decoded in memory; md5-pinned like test_boot).
"""

import base64
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dragon.machine import DragonMachine

HERE = os.path.dirname(os.path.abspath(__file__))
ROM_B64 = os.path.join(HERE, "..", "roms", "d32.rom.b64")
ROM_MD5 = "3420b96031078a4ef408cad7bf21a33f"


def make_machine(rom_path=None):
    if rom_path is None:
        with open(ROM_B64, "rb") as f:
            rom = base64.b64decode(b"".join(f.read().split()))
    else:
        with open(rom_path, "rb") as f:
            rom = f.read()
    assert hashlib.md5(rom).hexdigest() == ROM_MD5, "unexpected ROM image"
    return DragonMachine(rom)


def main(argv):
    n = 500
    rom_path = None
    args = argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--rom":
            rom_path = args[i + 1]
            i += 2
        else:
            n = int(args[i])
            i += 1
    m = make_machine(rom_path)
    c = m.cpu
    for _ in range(n):
        print("%04x| a=%02x b=%02x cc=%02x dp=%02x x=%04x y=%04x "
              "u=%04x s=%04x" % (c.pc, c.a, c.b, c.cc, c.dp,
                                 c.x, c.y, c.u, c.s))
        m.step()  # full machine step: instruction + frame/FS edges


if __name__ == "__main__":
    main(sys.argv)
