# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dragon 32 machine acceptance tests: real ROM boot + PRINT 9.

The whole chain is ours: m6809 core (ported from the SuperPET Rung E
core) + dragon/ machine layer (bus, SAM, PIAs, keyboard matrix, VDG
text).  The vendored DragonPy package is NOT imported here.
"""

import os
import unittest

from dragon.machine import DragonMachine, FRAME_CYCLES
from dragon.keyboard import Keyboard
from dragon.screen import char_from_byte

ROM_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "roms", "d32.rom")
ROM_MD5 = "3420b96031078a4ef408cad7bf21a33f"

BOOT_FRAMES = 120


def make_machine():
    import hashlib
    rom = open(ROM_PATH, "rb").read()
    assert len(rom) == 0x4000
    assert hashlib.md5(rom).hexdigest() == ROM_MD5, "unexpected ROM image"
    return DragonMachine(rom)


class TestKeyboardMatrix(unittest.TestCase):
    def test_idle_rows(self):
        k = Keyboard()
        self.assertEqual(k.rows_for_columns(0x00), 0xFF)

    def test_pressed_key_active_column(self):
        k = Keyboard()
        k.down(2, 4)  # 'R'
        # column 2 active (bit clear), rows: PA4 (bit 4) cleared
        self.assertEqual(k.rows_for_columns(0xFB), 0xEF)
        # same key, column NOT selected -> idle
        self.assertEqual(k.rows_for_columns(0xFF), 0xFF)


class TestScreenDecode(unittest.TestCase):
    def test_letter(self):
        self.assertEqual(char_from_byte(0x04), "D")  # sign-on 'D'

    def test_digit(self):
        self.assertEqual(char_from_byte(0x39), "9")


class TestSam(unittest.TestCase):
    def test_display_offset_law(self):
        from dragon.machine import SAM
        s = SAM()
        s.write(0xFFC9, 1)  # F1 set (offset 2)
        self.assertEqual(s.screen_base, 0x0400)
        s.write(0xFFC7, 1)  # F0 also set (offset 3)
        self.assertEqual(s.screen_base, 0x600)
        s2 = SAM()
        s2.write(0xFFC7, 1)  # F0 alone (offset 1)
        self.assertEqual(s2.screen_base, 0x0200)

    def test_map_type_pair(self):
        from dragon.machine import SAM
        s = SAM()
        s.write(0xFFDF, 1)  # TY set -> map type 1
        self.assertEqual(s.map_type, 1)
        s.write(0xFFDE, 1)  # TY clear -> map type 0
        self.assertEqual(s.map_type, 0)


class TestBoot(unittest.TestCase):
    """Acceptance target 1: boot the real ROM to the sign-on + OK."""

    def setUp(self):
        self.m = make_machine()
        self.m.run_frames(BOOT_FRAMES)

    def test_sign_on(self):
        screen = self.m.screen_string()
        self.assertIn("(C) 1982 DRAGON DATA LTD", screen)
        self.assertIn("16K BASIC INTERPRETER 1.0", screen)
        self.assertIn("(C) 1982 BY MICROSOFT", screen)

    def test_ok_prompt(self):
        self.assertIn("OK", self.m.screen_text())

    def test_reset_vector_law(self):
        # map-type-0 ROM mirror: reset vector reads ROM $BFFE/$BFFF
        self.assertEqual(self.m.read(0xFFFE), 0xB3)
        self.assertEqual(self.m.read(0xFFFF), 0xB4)


class TestPrint9(unittest.TestCase):
    """Acceptance target 2: PRINT 9 through the real keyboard matrix."""

    def test_print_9(self):
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        m.type_line("PRINT 9\r")
        m.run_frames(80)
        screen = m.screen_string()
        self.assertIn("PRINT 9", screen)
        self.assertIn("9", screen)


if __name__ == "__main__":
    unittest.main()


class TestShiftedKeys(unittest.TestCase):
    """SHIFT+2 = double quote [C, verified against the real ROM echo]."""

    def test_shift2_quote(self):
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        m.type_line("{2}")
        m.run_frames(40)
        screen = m.screen_string()
        self.assertIn('"', screen)


class TestMachineReset(unittest.TestCase):
    """The RESET line resets the CPU AND both PIAs [C MC6821];
    RAM survives (warm start), so the re-boot goes straight to OK."""

    def test_reset_clears_pias_warm_boots(self):
        import random
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        self.assertIn("DRAGON DATA", m.screen_string())
        # adversarial PIA storm: random ctrl/data writes for 300 frames
        rng = random.Random(42)
        for _ in range(300):
            for _ in range(rng.randrange(1, 5)):
                m.write(0xFF00 + rng.randrange(4), rng.randrange(256))
            m.run_frames(1)
        self.assertNotEqual((m.pia0.a_ctrl, m.pia0.b_ddr), (0, 0xFF))
        m.reset()
        self.assertEqual((m.pia0.a_ctrl, m.pia0.b_ctrl), (0, 0))
        self.assertEqual((m.pia1.a_ctrl, m.pia1.b_ctrl), (0, 0))
        self.assertEqual((m.pia0.a_ddr, m.pia0.b_ddr), (0, 0))
        m.run_frames(BOOT_FRAMES)
        screen = m.screen_string()
        self.assertIn("OK", screen)          # warm start reaches OK


class TestTypeLineShiftChars(unittest.TestCase):
    """Traced Dragon shift law [C, echo probe through the real ROM]:
    SHIFT+1..9 = ! " # $ % & ' ( ); SHIFT+, . - ; : / = < > = + * ?."""

    def test_shifted_chars_echo(self):
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        m.type_line('PRINT"$"?<>+!%&()*=\r')
        m.run_frames(80)
        screen = m.screen_string()
        self.assertIn('PRINT"$"?<>+!%&()*=', screen)

    def test_brackets_absent_raise(self):
        # the Dragon matrix has no bracket keys: typing one must raise
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        with self.assertRaises(ValueError):
            m.type_line("[")
