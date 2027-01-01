#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Render the current Dragon 32 screen to a PNG.

Demo of the S3 VDG framebuffer (dragon/vdg.py).  Boots the machine,
optionally types a line, sets the display mode (white-box for graphics
modes, because keyin restores alpha text after every echoed character
[C keyin law]), and writes a 256x192 PNG.

Usage:
  python3 tools/screenshot.py out.png [basic line to type] [mode]

Examples:
  python3 tools/screenshot.py /tmp/boot.png
  python3 tools/screenshot.py /tmp/pset.png 'PMODE 4,1:SCREEN 1,1:PSET(130,3)' G6R
  python3 tools/screenshot.py /tmp/text.png 'PRINT "HELLO"'
"""
import sys

sys.path.insert(0, ".")

from dragon.tests.test_boot import BOOT_FRAMES, make_machine
from dragon import vdg

# PMODE name -> (pb, sam_v, display_offset)  [C, from SCREEN traces]
PMODE_STATE = {
    "G2R": (0xB8, 3, 3),  # PMODE 0, page 1
    "G3C": (0xC8, 4, 3),  # PMODE 1
    "G3R": (0xD8, 5, 3),  # PMODE 2
    "G6C": (0xE8, 6, 3),  # PMODE 3
    "G6R": (0xF8, 6, 3),  # PMODE 4
}


def main():
    out = sys.argv[1]
    line = sys.argv[2] if len(sys.argv) > 2 else None
    mode = sys.argv[3] if len(sys.argv) > 3 else None

    m = make_machine()
    m.run_frames(BOOT_FRAMES)
    if line:
        # parens via shift-matrix: {8} = '(' and {9} = ')'
        typed = (line.replace("(", "{8}").replace(")", "{9}")
                     .replace('"', "{2}"))
        m.type_line(typed + "\r")
        m.run_frames(40)

    if mode in PMODE_STATE:
        pb, v, off = PMODE_STATE[mode]
        m.pia1.b_data = pb
        m.sam.vdg_mode = v
        m.sam.display_offset = off

    f, name = m.framebuffer()
    print("mode:", name)
    vdg.write_png(f, out)
    print("wrote", out)


if __name__ == "__main__":
    main()
