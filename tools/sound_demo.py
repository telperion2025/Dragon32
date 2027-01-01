#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5 demo: capture ROM SOUND output to a WAV file.

Boots the machine, types SOUND statements, captures the 6-bit DAC
writes (dragon/sound.py) and synthesizes a WAV.

Usage: python3 tools/sound_demo.py /tmp/sound.wav
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dragon.tests.test_boot import BOOT_FRAMES, make_machine
from dragon.sound import SoundOut


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/dragon_sound.wav"
    m = make_machine()
    m.run_frames(BOOT_FRAMES)
    so = SoundOut()
    so.attach(m)
    # a little tune: three pitches (SOUND pitch,duration)
    m.type_line("SOUND 8,1\r")
    m.run_frames(30)
    m.type_line("SOUND 4,1\r")
    m.run_frames(30)
    m.type_line("SOUND 1,1\r")
    m.run_frames(40)
    so.detach()
    n = so.to_wav(out)
    print("wrote", out, "(%d samples, %d DAC events)"
          % (n, len(so.times)))


if __name__ == "__main__":
    main()
