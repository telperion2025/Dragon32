"""S3 VDG tests.

Unit tests are pure (packing laws from real-ROM PSET traces [C]).
The ROM acceptance test boots once (~30 s) and verifies the full chain:
BASIC PMODE/SCREEN/PSET -> buffer RAM -> VDG decode of a pixel.
"""

import unittest

from dragon import vdg
from dragon.vdg import BLACK, BUFF, GREEN, RED

V, PB = 3, 0  # PMODE-family SAM V mirror value (V bits unused for GM)


def blank_ram():
    return bytearray(0x8000)


class TestModeDecode(unittest.TestCase):
    """Wiring law [C]: PMODE n,SCREEN 1,1 -> pb 0xB8..0xF8, V mirror."""

    def test_pmode_table(self):
        expected = {
            0: ("G2R", 0xB8, 3),
            1: ("G3C", 0xC8, 4),
            2: ("G3R", 0xD8, 5),
            3: ("G6C", 0xE8, 6),
            4: ("G6R", 0xF8, 6),
        }
        for pmode, (name, pb, sam_v) in expected.items():
            self.assertEqual(vdg.mode_name(sam_v, pb), name, pmode)

    def test_screen_css_clear(self):
        # SCREEN 1,0: same minus bit 3 (CSS)
        self.assertEqual(vdg.mode_name(6, 0xE8 & ~0x08), "G6C")

    def test_alpha_family(self):
        self.assertEqual(vdg.mode_name(0, 0x00), "ALPHA_INT")
        self.assertEqual(vdg.mode_name(0, 0x10), "ALPHA_EXT")
        self.assertEqual(vdg.mode_name(2, 0x00), "SG8")
        self.assertEqual(vdg.mode_name(4, 0x00), "SG12")
        self.assertEqual(vdg.mode_name(7, 0x00), "DMA")

    def test_geometry_table(self):
        self.assertEqual(vdg.GEOMETRY["G2R"], (128, 96, 1))
        self.assertEqual(vdg.GEOMETRY["G3C"], (128, 96, 2))
        self.assertEqual(vdg.GEOMETRY["G3R"], (128, 192, 1))
        self.assertEqual(vdg.GEOMETRY["G6C"], (128, 192, 2))
        self.assertEqual(vdg.GEOMETRY["G6R"], (256, 192, 1))


class TestGraphicsPacking(unittest.TestCase):
    """Buffer packing law [C] -> rendered dot colour.

    ROM PSET law: bit 7 = leftmost; x-pairs in 128-wide modes,
    y-pairs in 96-line modes; PSET(130,3) sets bit 7-(x%16)//2 etc.
    """

    BASE = 0x0600

    def dot(self, f, x, y):
        return f.get(x, y)

    def test_g6r_1bit_1dot(self):
        # PMODE 4: addr = y*32 + x//8, bit 7-(x%8)  [C]
        ram = blank_ram()
        ram[self.BASE + 3 * 32 + 129 // 8] = 0x40  # bit 6 -> dot x=129
        f = vdg.render_graphics(ram, self.BASE, "G6R", css=True)
        self.assertEqual(self.dot(f, 129, 3), BUFF)
        self.assertEqual(self.dot(f, 128, 3), BLACK)
        self.assertEqual(self.dot(f, 130, 3), BLACK)
        f2 = vdg.render_graphics(ram, self.BASE, "G6R", css=False)
        self.assertEqual(self.dot(f2, 129, 3), GREEN)

    def test_g2r_xpair_ypair(self):
        # PMODE 0: addr = (y//2)*16 + x//16, bit 7-(x%16)//2; pixel
        # spans 2 dots x 2 scanlines [C]
        ram = blank_ram()
        ram[self.BASE + (4 // 2) * 16 + 130 // 16] = 0x40  # bit 6 -> x 130-131
        f = vdg.render_graphics(ram, self.BASE, "G2R", css=False)
        for x in (130, 131):
            for y in (4, 5):
                self.assertEqual(self.dot(f, x, y), GREEN, (x, y))
        for x in (126, 127, 128, 129, 132, 133):
            self.assertEqual(self.dot(f, x, 4), BLACK)

    def test_g3c_code_pairs(self):
        # PMODE 1: addr = (y//2)*32 + x//8, code = (x%8)//2 at bits
        # (7-2c, 6-2c) [C]
        ram = blank_ram()
        ram[self.BASE + (4 // 2) * 32 + 130 // 8] = 0x30  # code 3 at c=1
        f = vdg.render_graphics(ram, self.BASE, "G3C", css=False)
        # code 3 + CSS 0 -> red, x-pair 130-131, y-pair 4-5
        for x in (130, 131):
            for y in (4, 5):
                self.assertEqual(self.dot(f, x, y), RED, (x, y))
        # unset 2-bit code renders code 0 (green), not black [S]
        self.assertEqual(self.dot(f, 128, 4), GREEN)

    def test_g6r_full_line(self):
        # every byte of a row is displayed (16 bytes -> 128 dots)
        ram = blank_ram()
        for b in range(32):
            ram[self.BASE + 100 * 32 + b] = 0xFF
        f = vdg.render_graphics(ram, self.BASE, "G6R", css=True)
        for x in range(0, 256, 17):
            self.assertEqual(self.dot(f, x, 100), BUFF, x)
        self.assertEqual(self.dot(f, 128, 99), BLACK)


class TestAlpha(unittest.TestCase):
    def test_glyph_and_inv(self):
        ram = blank_ram()
        ram[0x0400] = 0x21  # 'A'
        ram[0x0401] = 0x21 | 0x40  # inverse video
        f = vdg.render_alpha(ram, 0x0400, css=False)
        # 'A' row 0 is a single dot at x=2; inverse swaps fg/bg
        self.assertEqual(f.get(2, 0), GREEN)
        self.assertEqual(f.get(0, 0), BLACK)
        self.assertEqual(f.get(2 + 8, 0), BLACK)  # inverted: dot goes black
        self.assertEqual(f.get(8, 0), GREEN)     # inverted: bg goes green

    def test_border_black(self):
        f = vdg.render_alpha(blank_ram(), 0x0400, css=False)
        self.assertEqual(f.border, BLACK)


class TestRomPmode(unittest.TestCase):
    """ROM acceptance: PMODE 4,1:SCREEN 1,1:PSET(130,3) then check
    the buffer byte [C] and white-box render (pb/V values from the
    SCREEN traces [C])."""

    def test_pmode4_pset_and_render(self):
        from dragon.tests.test_boot import BOOT_FRAMES, make_machine

        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        m.type_line("PMODE 4,1:SCREEN 1,1:PSET{8}130,3{9}\r")
        # packing law [C]: byte $0600 + 3*32 + 16, bit 7-(130%8)=5
        self.assertEqual(m.ram[0x0600 + 3 * 32 + 16], 0x20)
        # White-box the VDG inputs to the traced SCREEN 1,1 state:
        # pb $F8 (GM=7 G6R, CSS=1), SAM V=6, base $0600 [C].
        m.pia1.b_data = 0xF8
        m.sam.vdg_mode = 6
        m.sam.display_offset = 3  # page 1 -> base $0600 [C base law]
        f, name = m.framebuffer()
        self.assertEqual(name, "G6R")
        # bit 5 of byte 16 lights dot x=130 exactly
        self.assertEqual(f.get(130, 3), BUFF)
        self.assertEqual(f.get(129, 3), BLACK)
        self.assertEqual(f.get(131, 3), BLACK)


if __name__ == "__main__":
    unittest.main()
