#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S6 demo: mount a cartridge and boot the real ROM.

With a real .rom image:
  python3 tools/mount_rom.py path/to/cart.rom

Without an argument, a synthetic "DK" autostart cartridge is built
(hand-assembled 6809 that fills the screen buffer with letters via
the PIA/VDG and spins), demonstrating the autostart handoff [C]:
the boot ROM jumps to $C002 and BASIC never starts.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dragon.cartridge import Cartridge
from dragon.tests.test_boot import BOOT_FRAMES, make_machine


# synthetic autostart cart, hand-assembled 6809 [C DK law]:
# $C002: LDX #$0400        CE 04 00
# $C005: LDA ,X+           A6 80
# $C007: ADDA #$40         8B 40        (rotate letters)
# $C009: STA ,X+           A7 80
# $C00B: CMPX #$0600       8C 06 00
# $C00E: BNE $C005         26 F5
# $C010: LDA #$F8          86 F8        (G6R, CSS set)
# $C012: STA $FF22         B7 FF 22
# $C015: BRA $C015         20 FE
DK_DEMO = bytes([
    0x44, 0x4B,
    0xCE, 0x04, 0x00,
    0xA6, 0x80,
    0x8B, 0x40,
    0xA7, 0x80,
    0x8C, 0x06, 0x00,
    0x26, 0xF5,
    0x86, 0xF8,
    0xB7, 0xFF, 0x22,
    0x20, 0xFE,
])


def main():
    if len(sys.argv) > 1:
        with open(sys.argv[1], "rb") as f:
            rom = f.read()
    else:
        rom = DK_DEMO
    cart = Cartridge(rom)
    print("cart: %d bytes at $%04X, autostart=%s"
          % (cart.size, cart.base, cart.autostart))
    m = make_machine()
    m.mount_cart(cart)
    m.run_frames(BOOT_FRAMES)
    print("pc after boot: $%04X" % m.cpu.pc)
    if cart.autostart:
        print("BASIC never started (no sign-on):",
              "BASIC INTERPRETER" not in m.screen_string())
    else:
        print("screen:", repr(m.screen_string()))


if __name__ == "__main__":
    main()
