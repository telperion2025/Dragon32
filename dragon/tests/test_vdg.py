# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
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


class TestAlphaExt(unittest.TestCase):
    """S7 external-alpha laws [S]."""

    BASE = 0x0400

    def test_mode_names(self):
        self.assertEqual(vdg.mode_name(6, 0x00), "SG24")
        self.assertEqual(vdg.mode_name(2, 0x00), "SG8")

    def test_ext_char_blank(self):
        # Dragon has no external character ROM: bit7=0 cell is black [S]
        ram = blank_ram()
        ram[self.BASE] = 0x21  # 'A' code, but no ext ROM -> blank
        f = vdg.render_alpha_ext(ram, self.BASE, css=False)
        for x in range(8):
            for y in range(12):
                self.assertEqual(f.get(x, y), BLACK, (x, y))

    def test_sg6_two_colours(self):
        # bit7=1, bit6=C, bits 0-5 = 2x3 grid; Dragon quirk: only
        # C picks between blue and red [C house spec]
        ram = blank_ram()
        ram[self.BASE] = 0x80 | 0x01      # C=0, top-left subpixel
        ram[self.BASE + 1] = 0x80 | 0x40 | 0x10  # C=1, bottom-left (bit 4)
        f = vdg.render_alpha_ext(ram, self.BASE, css=False)
        # subpixels are 4x4: top-left of cell 0 = (0..3, 0..3)
        self.assertEqual(f.get(0, 0), vdg.BLUE)
        self.assertEqual(f.get(4, 4), BLACK)   # bit1 unset
        self.assertEqual(f.get(8 + 0, 8), vdg.RED)   # cell 1 bottom-left
        # CSS1 set: +4 table shift -> magenta / orange
        f1 = vdg.render_alpha_ext(ram, self.BASE, css=True)
        self.assertEqual(f1.get(0, 0), vdg.MAGENTA)
        self.assertEqual(f1.get(8, 8), vdg.ORANGE)


class TestSgExt(unittest.TestCase):
    """S7 SG8/SG12/SG24 laws [S]: 32-byte rows, k scan lines shown
    per row, cell decode = internal-alpha law.  Buffers are filled
    with 0x20 (space) so untouched cells decode black."""

    BASE = 0x0600

    def sg_ram(self, nbytes):
        ram = blank_ram()
        for i in range(nbytes):
            ram[self.BASE + i] = 0x20
        return ram

    def test_sg8_segments(self):
        ram = self.sg_ram(2048)
        # '@' (code 0) has a dot at x=2 in glyph row 0; buffer row 0
        # shows cell scan lines 0-2, so only line 0 lights up.
        ram[self.BASE] = 0x00
        f = vdg.render_sg_ext(ram, self.BASE, css=False, name="SG8")
        self.assertEqual(f.get(2, 0), GREEN)
        self.assertEqual(f.get(2, 1), BLACK)   # line 1 -> glyph row 1: no dot at x=2 ('.#.#.')
        # buffer row 1 shows lines 3-5: untouched (space) -> black
        self.assertEqual(f.get(2, 3), BLACK)

    def test_sg8_sg4_cell(self):
        ram = self.sg_ram(2048)
        # SG4 top-left quadrant covers cell lines 0-5, x 0-3; buffer
        # row 0 only shows lines 0-2.
        ram[self.BASE] = 0x80 | (RED << 4) | 0x01
        f = vdg.render_sg_ext(ram, self.BASE, css=False, name="SG8")
        self.assertEqual(f.get(0, 0), RED)
        self.assertEqual(f.get(4, 0), BLACK)
        self.assertEqual(f.get(0, 6), BLACK)  # buffer row 2 = space

    def test_sg12_segments(self):
        ram = self.sg_ram(3072)
        ram[self.BASE] = 0x00  # '@' dot at x=2 in glyph row 0
        f = vdg.render_sg_ext(ram, self.BASE, css=False, name="SG12")
        # row 0 shows lines 0-1 (glyph row 0: dot at x=2)
        self.assertEqual(f.get(2, 0), GREEN)
        self.assertEqual(f.get(2, 1), BLACK)   # ROWMAP[1] = glyph row 1 ('.#.#.'): no dot at x=2
        # row 1 shows lines 2-3 (glyph rows 1-2: no dot at x=2)
        self.assertEqual(f.get(2, 2), BLACK)

    def test_sg24_lines(self):
        ram = self.sg_ram(6144)
        ram[self.BASE] = 0x00
        f = vdg.render_sg_ext(ram, self.BASE, css=False, name="SG24")
        # row 0 shows cell line 0 only
        self.assertEqual(f.get(2, 0), GREEN)
        self.assertEqual(f.get(2, 1), BLACK)


class TestDma(unittest.TestCase):
    """S7 DMA law [S]: 32 B/line, bit 7 = leftmost, buff/green."""

    BASE = 0x0600

    def test_dma_bits(self):
        ram = blank_ram()
        ram[self.BASE + 3 * 32] = 0x80  # line 3, leftmost pixel
        f = vdg.render_dma(ram, self.BASE, css=False)
        self.assertEqual(f.get(0, 3), GREEN)
        self.assertEqual(f.get(1, 3), BLACK)
        f1 = vdg.render_dma(ram, self.BASE, css=True)
        self.assertEqual(f1.get(0, 3), BUFF)

    def test_render_dispatch(self):
        # render(machine) routes the new modes; use a light fake
        class Fake:
            pass

        ram = blank_ram()
        ram[0x0600] = 0x80
        for v, pb, name in ((0, 0x10, "ALPHA_EXT"), (2, 0x00, "SG8"),
                            (4, 0x00, "SG12"), (6, 0x00, "SG24"),
                            (7, 0x00, "DMA")):
            m = Fake()
            m.ram = ram
            m.sam = Fake()
            m.sam.vdg_mode = v
            m.sam.screen_base = 0x0600
            m.pia1 = Fake()
            m.pia1.b_data = pb
            f, got = vdg.render(m)
            self.assertEqual(got, name)
