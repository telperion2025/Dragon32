# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S6/D64: Dragon 64 second ROM + 64K BASIC acceptance tests.

Laws under test [C from vendored Dragon 64 BASIC source + ECBOEM]:
- PIA1 PB2 ROM select: driven low -> ROM 2 at the $8000-$BFFF mirror.
- EXEC with no argument jumps to [EXECAD] = BOOT64: copies ROM 2 into
  RAM $C000-$FEFF (SAM map 0 read / map 1 write alternation) and cold
  enters 64K BASIC at $C000.
- On a 64K machine (RAM >= $C000) map type 1 serves RAM at
  $C000-$FFDF for reads AND writes.

ROM images are committed base64-encoded (roms/d64_1.rom.b64,
d64_2.rom.b64, from Abdess/retrobios); decoding keeps the repo
binary-clean.
"""

import base64
import hashlib
import os
import unittest

from dragon.machine import DragonMachine

HERE = os.path.dirname(__file__)
ROM1_B64 = os.path.join(HERE, "..", "..", "roms", "d64_1.rom.b64")
ROM2_B64 = os.path.join(HERE, "..", "..", "roms", "d64_2.rom.b64")
ROM1_MD5 = "5f0bee59710e55f5880e74890912ed78"
ROM2_MD5 = "fd91edce7be5e7c2d88e46b76956a8aa"

BOOT_FRAMES = 120


def _decode_rom(path, md5):
    with open(path, "rb") as f:
        rom = base64.b64decode(b"".join(f.read().split()))
    assert hashlib.md5(rom).hexdigest() == md5, "unexpected ROM image"
    assert len(rom) == 0x4000
    return rom


def make_d64():
    rom1 = _decode_rom(ROM1_B64, ROM1_MD5)
    rom2 = _decode_rom(ROM2_B64, ROM2_MD5)
    return DragonMachine(rom1, ram_size=0x10000, rom2=rom2)


class TestRomSelect(unittest.TestCase):
    """PB2 select law, white-box [C]."""

    def setUp(self):
        self.m = make_d64()

    def test_default_is_rom1(self):
        # DDRB bit 2 clear -> PB2 input, pulled high -> ROM 1
        self.assertIs(self.m.selected_rom(), self.m.rom)
        self.assertEqual(self.m.read(0x8000), self.m.rom[0])

    def test_pb2_low_selects_rom2(self):
        p = self.m.pia1
        p.write_ctrl("b", 0x00)  # ctrl bit 2 clear: DDR selected next
        p.write_data("b", 0x04)  # DDRB: bit 2 output
        p.write_ctrl("b", 0x04)  # ctrl bit 2 set: data selected next
        p.write_data("b", 0x00)  # PB: bit 2 driven low
        self.assertIs(self.m.selected_rom(), self.m.rom2)
        self.assertEqual(self.m.read(0x8000), self.m.rom2[0])

    def test_pb2_high_selects_rom1(self):
        p = self.m.pia1
        p.write_ctrl("b", 0x00)
        p.write_data("b", 0x04)  # DDRB bit 2 output
        p.write_ctrl("b", 0x04)
        p.write_data("b", 0x04)  # PB bit 2 driven high
        self.assertIs(self.m.selected_rom(), self.m.rom)

    def test_acia_registers(self):
        # S7: full 6551 model (dragon/acia.py); TXRDY set at idle,
        # DCD/DSR read "no carrier/dataset" [S], full driver law in
        # dragon/tests/test_acia.py
        self.assertEqual(self.m.read(0xFF05) & 0x10, 0x10)  # TXRDY
        self.m.write(0xFF06, 0x98)  # D64 HDRINI writes the ACIA
        self.assertEqual(self.m.ram[0xFF06], 0x00)  # swallowed, not RAM


class TestMapOne64K(unittest.TestCase):
    """Map-1 upper RAM read/write law on a 64K machine [C]."""

    def setUp(self):
        self.m = make_d64()
        self.m.sam.write(0xFFDF, 1)  # TY set -> map type 1

    def test_upper_ram_read_write(self):
        self.m.write(0xC123, 0x5A)
        self.assertEqual(self.m.read(0xC123), 0x5A)

    def test_8000_alias_copy(self):
        # map-1 write at $8000-$BFFF copies the selected ROM byte
        self.assertEqual(self.m.read(0x8000), self.m.rom[0])
        self.m.write(0x8000, 0xFF)
        self.assertEqual(self.m.ram[0x8000], self.m.rom[0])

    def test_map0_ignores_upper_writes(self):
        self.m.sam.write(0xFFDE, 1)  # map type 0
        self.m.write(0xC123, 0x5A)
        self.assertNotEqual(self.m.read(0xC123), 0x5A)


class TestD64Boot(unittest.TestCase):
    """Acceptance: 32K-mode boot, then EXEC -> 64K BASIC."""

    def test_exec_switches_to_64k_basic(self):
        m = make_d64()
        m.run_frames(BOOT_FRAMES)
        screen = m.screen_string()
        self.assertIn("DRAGON", screen)  # 32K-mode sign-on
        m.type_line("EXEC\r")
        m.run_frames(BOOT_FRAMES)
        screen = m.screen_string()
        self.assertIn("MICROSOFT", screen)  # 64K BASIC sign-on
        self.assertIn("1983", screen)
        # ROM 2 code now lives in RAM at $C000 (BOOT64 copy law)
        self.assertEqual(bytes(m.ram[0xC000:0xC010]),
                         bytes(m.rom2[0:0x10]))


if __name__ == "__main__":
    unittest.main()
