# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S6 cartridge tests.

Unit tests check the mount/size/signature laws.  ROM acceptance
boots the real ROM with a synthetic "DK" cartridge and verifies the
autostart handoff [C], plus the no-signature path and the CART
line.  Laws: docs/dragon32/s6-cartridge-notes.md.
"""

import unittest

from dragon.cartridge import CART_BASE, Cartridge, SIGNATURE
from dragon.tests.test_boot import BOOT_FRAMES, make_machine


# synthetic autostart cart [C law]: "DK" signature, then at $C002:
#   LDA #$5A / STA $6000 / BRA *   (hand-assembled, 6809)
DK_CART = bytes([0x44, 0x4B,
                 0x86, 0x5A,        # C002: LDA #$5A
                 0xB7, 0x60, 0x00,   # C004: STA $6000
                 0x20, 0xFE])        # C007: BRA C007
BLANK_CART = bytes([0x55, 0xAA, 0x12, 0x34])


class TestCartridgeUnit(unittest.TestCase):
    def test_signature_law(self):
        self.assertEqual(SIGNATURE, b"DK")
        self.assertTrue(Cartridge(DK_CART).autostart)
        self.assertFalse(Cartridge(BLANK_CART).autostart)

    def test_size_limits(self):
        big = bytes(0xFF01 - CART_BASE)
        with self.assertRaises(ValueError):
            Cartridge(big)
        with self.assertRaises(ValueError):
            Cartridge(b"")
        c = Cartridge(DK_CART)
        self.assertEqual(c.size, len(DK_CART))
        self.assertEqual(c.read(CART_BASE), 0x44)
        self.assertEqual(c.read(CART_BASE + 1), 0x4B)
        self.assertEqual(c.read(CART_BASE + 8), 0xFE)
        self.assertEqual(c.read(CART_BASE + len(DK_CART)), 0x00)  # unpopulated


class TestCartRom(unittest.TestCase):
    """One boot each: DK autostart [C], plain cart -> BASIC, CART line."""

    def test_dk_autostart(self):
        m = make_machine()
        m.mount_cart(DK_CART)
        m.run_frames(BOOT_FRAMES)
        # the ROM handed control to $C002: the cart wrote its magic
        # byte and is spinning in place; BASIC never started
        self.assertEqual(m.ram[0x6000], 0x5A)
        self.assertNotIn("BASIC INTERPRETER", m.screen_string())
        self.assertNotIn("OK", m.screen_string())
        # still executing inside the cart
        self.assertGreaterEqual(m.cpu.pc, CART_BASE)
        self.assertLess(m.cpu.pc, 0xFF00)

    def test_no_signature_boots_basic(self):
        m = make_machine()
        m.mount_cart(BLANK_CART)
        m.run_frames(BOOT_FRAMES)
        self.assertIn("BASIC INTERPRETER", m.screen_string())
        self.assertIn("OK", m.screen_string())
        # keyboard still works
        m.type_line("PRINT 9\r")
        m.run_frames(80)
        self.assertIn("9", m.screen_string())

    def test_cart_line_flag(self):
        m = make_machine()
        m.mount_cart(BLANK_CART)
        m.run_frames(BOOT_FRAMES)
        self.assertFalse(m.pia1.b_c1_flag)
        # the ROM leaves CB1 rising-edge with IRQ enabled [C]: the
        # flag latches on the release edge and drives the FIRQ line.
        # The FIRQ vector points at a stub of zero bytes (no handler
        # installed by BASIC [C]), so mask F first like a well-behaved
        # cart-aware program would.
        m.cpu.cc |= 0x40              # F mask
        m.cart_assert()
        self.assertFalse(m.pia1.b_c1_flag)
        m.cart_release()
        self.assertTrue(m.pia1.b_c1_flag)
        self.assertTrue(m.cpu.firq_line)
        # masked: machine survives, typing works
        m.type_line("PRINT 8\r")
        m.run_frames(80)
        self.assertIn("8", m.screen_string())
        # unmasking delivers the FIRQ into the $0106 zero stub: the
        # CPU executes NEG $00 filler and falls into the $010C IRQ
        # handler's JMP $9D3D without an interrupt frame, so the
        # machine derails exactly like real hardware [C, observed:
        # the stub contains 00 00 00 and no handler is installed]


if __name__ == "__main__":
    unittest.main()
