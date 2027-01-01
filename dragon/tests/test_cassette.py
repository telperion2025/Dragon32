# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S4 cassette acceptance: CSAVE capture decodes to verified blocks.

Slow (the ROM-driven leader makes the full run ~2 min); run with
  python3 -m unittest dragon.tests.test_cassette
"""
import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from dragon.cassette import (TapeOut, TapeIn, decode_bits, bits_to_bytes,
                             parse_blocks)
from dragon.machine import DragonMachine

ROM = base64.b64decode(
    open(os.path.join(os.path.dirname(__file__), "..", "..",
                     "roms", "d32.rom.b64")).read())


class TestCsaveBlocks(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.m = DragonMachine(ROM)
        cls.tape = TapeOut()
        cls.tape.attach(cls.m)
        cls.m.run_frames(120)
        cls.m.type_line("10 PRINT 9\r")
        cls.m.type_line('CSAVE {2}T{2}\r')
        cls.m.run_frames(320)
        cls.tape.detach()

    def test_boot_and_ok(self):
        scr = self.m.screen_string()
        self.assertIn("CSAVE \"T\"", scr)
        self.assertTrue(scr.rstrip().endswith("OK"),
                        "CSAVE did not return to OK:\n%s" % scr[-120:])

    def test_bits(self):
        bits = decode_bits(self.tape.events)
        self.assertGreater(len(bits), 2000)
        # leader is $55 bytes: alternating bits, LSB-first => starts 1
        self.assertEqual(bits[:16], [1, 0] * 8)

    def test_blocks(self):
        blocks = parse_blocks(bits_to_bytes(decode_bits(self.tape.events)))
        types = [t for t, _ in blocks]
        self.assertEqual(types, [0x00, 0x01, 0xFF])
        # filename block: 15-byte header, name space-padded
        typ, payload = blocks[0]
        self.assertEqual(len(payload), 15)
        self.assertEqual(payload[0], ord("T"))
        self.assertEqual(bytes(payload[8:]), b"\x00" * 7)
        # data block == tokenized program image in RAM ($1E01) [C]
        self.assertEqual(blocks[1][1], bytes(self.m.ram[0x1E01:0x1E0B]))
        # EOF block empty
        self.assertEqual(blocks[2], (0xFF, b""))


if __name__ == "__main__":
    unittest.main()


class TestCloadRoundTrip(unittest.TestCase):
    """S4 acceptance: CSAVE capture -> cassette input -> CLOAD -> LIST.

    The playback goes through the ROM's own read routines ($BDA5/$BD91/
    $BD8A pulse-width law); no synthetic injection of block data."""

    def test_round_trip(self):
        # machine A: save
        a = DragonMachine(ROM)
        tape = TapeOut()
        tape.attach(a)
        a.run_frames(120)
        a.type_line("10 PRINT 9\r")
        a.type_line('CSAVE {2}T{2}\r')
        a.run_frames(320)
        tape.detach()
        self.assertTrue(a.screen_string().rstrip().endswith("OK"))
        # machine B: cold boot, NEW, CLOAD with the capture mounted
        b = DragonMachine(ROM)
        b.run_frames(120)
        b.type_line("NEW\r")
        tin = TapeIn(tape.events)
        tin.attach(b)
        b.type_line("CLOAD\r")
        b.run_frames(400)
        tin.detach()
        self.assertTrue(b.screen_string().rstrip().endswith("OK"),
                        b.screen_string()[-120:])
        b.type_line("LIST\r")
        b.run_frames(60)
        self.assertIn("10 PRINT 9", b.screen_string())
        # program image landed in RAM where CSAVE read it from [C]
        self.assertEqual(bytes(b.ram[0x1E01:0x1E0B]),
                         bytes(a.ram[0x1E01:0x1E0B]))


if __name__ == "__main__":
    unittest.main()


class TestCasMount(unittest.TestCase):
    """S4 acceptance: a real .cas image mounts through the ROM's own
    writer and reader.  Slow (~3 min for the full load); run with
      python3 -m unittest dragon.tests.test_cassette.TestCasMount
    """

    CAS = os.path.join(os.path.dirname(__file__), "..", "..",
                       "resources", "Cassette_games",
                       "Sorcerer Of Claymorgue Castle "
                       "(1983)(Adventure International UK)[!].cas")

    @classmethod
    def setUpClass(cls):
        from dragon.cassette import (parse_blocks,
                                     blocks_to_events_via_rom)
        cls.blocks = parse_blocks(open(cls.CAS, "rb").read())
        # file 1 = loader ADVENT (filename + data + EOF)
        cls.file1 = []
        for t, pl in cls.blocks:
            cls.file1.append((t, pl))
            if t == 0xFF:
                break
        cls.syn = blocks_to_events_via_rom(cls.file1, ROM)

    def test_cas_parses(self):
        self.assertEqual(len(self.blocks), 123)
        self.assertEqual(self.file1[0][1][:6], b"ADVENT")
        self.assertEqual([t for t, _ in self.file1], [0x00, 0x01, 0xFF])

    def test_synthesis_decodes_clean(self):
        from dragon.cassette import decode_bits, bits_to_bytes
        bs = bits_to_bytes(decode_bits(
            zip(self.syn[0], self.syn[1])))
        from dragon.cassette import parse_blocks
        self.assertEqual(parse_blocks(bs), self.file1)

    def test_cloadm_advent_runs_loader(self):
        from dragon.cassette import TapeIn
        # full-tape variant: loader consumes the $87 chunks through the
        # ROM reader; bounded frame budget (the full game is ~3 min).
        from dragon.cassette import blocks_to_events_via_rom
        syn = blocks_to_events_via_rom(self.blocks[:9], ROM)
        c = DragonMachine(ROM)
        c.run_frames(120)
        tin = TapeIn(syn)
        tin.attach(c)
        c.type_line("CLOADM {2}ADVENT{2}\r")
        c.run_frames(800)
        scr = c.screen_text()
        self.assertIn("ADVENTURE INTERNATIONAL", "\n".join(scr))
        self.assertIn("CLAYMORGUE", "\n".join(scr))
