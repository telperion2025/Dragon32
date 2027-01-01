# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5 peripheral tests.

Unit tests are synthetic (hook laws).  The ROM acceptance tests
boot the machine once each (~30 s) and drive SOUND, JOYSTK and
PRINT#-2 through the real ROM, then check the captured DAC event
stream, the printed pot values, the printer bytes, and snapshot
replay determinism.  Laws: docs/dragon32/s5-peripherals-notes.md.
"""

import json
import os
import tempfile
import unittest
import wave

from dragon import snapshot
from dragon.joystick import Joystick
from dragon.printer import PrinterCapture
from dragon.sound import SoundOut
from dragon.tests.test_boot import BOOT_FRAMES, make_machine


class TestPrinterCaptureUnit(unittest.TestCase):
    def test_strobe_law(self):
        """PB data byte followed by a $FF20 write with bit 1 set is a
        printer byte; other PB writes (keyboard scan) are ignored."""
        from dragon.tests.test_boot import make_machine
        m = make_machine()
        cap = PrinterCapture()
        cap.attach(m)
        m.pia0.b_ctrl = 0x04                  # B side in data mode
        m.pia1.a_ctrl = 0x04                  # A side in data mode
        m.pia0.write_data("b", 0xDF)          # scan-like
        m.pia1.write_data("a", 0x02)          # strobe -> captures 0xDF
        m.pia0.write_data("b", 0x48)          # 'H'
        m.pia1.write_data("a", 0x02)
        m.pia0.write_data("b", 0x49)          # 'I'
        m.pia1.write_data("a", 0x02)
        m.pia0.write_data("b", 0x00)          # keyboard scan col 0
        m.pia0.write_data("b", 0xFF)          # scan, no strobe follows
        self.assertEqual(bytes(cap.data), bytes([0xDF, 0x48, 0x49]))
        cap.detach()

    def test_file_flush(self):
        from dragon.tests.test_boot import make_machine
        m = make_machine()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "out.txt")
            cap = PrinterCapture(path=path)
            cap.attach(m)
            m.pia0.b_ctrl = 0x04
            m.pia1.a_ctrl = 0x04
            m.pia0.write_data("b", 0x41)
            m.pia1.write_data("a", 0x02)
            cap.detach()
            with open(path, "rb") as f:
                self.assertEqual(f.read(), b"A")


class TestSnapshotUnit(unittest.TestCase):
    def test_roundtrip_state(self):
        m = make_machine()
        m.ram[0x100] = 0xAB
        m.cpu.pc = 0xB3B4
        m.cpu.x = 0x1234
        m.sam.display_offset = 3
        m.pia1.b_data = 0xF8
        m.keyboard.down(3, 5)
        st = snapshot.save(m)
        # mutate everything
        m.ram[0x100] = 0
        m.cpu.pc = 0
        m.cpu.x = 0
        m.sam.display_offset = 0
        m.pia1.b_data = 0
        m.keyboard.up(3, 5)
        snapshot.load(m, st)
        self.assertEqual(m.ram[0x100], 0xAB)
        self.assertEqual(m.cpu.pc, 0xB3B4)
        self.assertEqual(m.cpu.x, 0x1234)
        self.assertEqual(m.sam.display_offset, 3)
        self.assertEqual(m.pia1.b_data, 0xF8)
        self.assertIn((3, 5), m.keyboard.held)

    def test_json_roundtrip_and_rom_guard(self):
        m = make_machine()
        st = snapshot.save(m)
        js = json.loads(json.dumps(st))
        snapshot.load(m, js)
        # digest guard: tamper
        bad = dict(st)
        bad["rom_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            snapshot.load(m, bad)
        bad2 = dict(st)
        bad2["version"] = 99
        with self.assertRaises(ValueError):
            snapshot.load(m, bad2)


class TestSoundUnit(unittest.TestCase):
    def test_capture_chains(self):
        m = make_machine()
        so = SoundOut()
        so.attach(m)
        m.pia1.a_ctrl = 0x04                  # data mode
        m.pia1.write_data("a", 126)
        m.pia1.write_data("a", 252)
        self.assertEqual(list(so.values), [31, 63])
        so.detach()

    def test_wav_synth(self):
        m = make_machine()
        so = SoundOut()
        so.attach(m)
        m.pia1.a_ctrl = 0x04                  # data mode
        # S7 CB2 gate law [C]: the DAC reaches the audio output only
        # while CB2 is driven high (ctrl b3=1 set/reset, b4=1)
        m.pia1.write_ctrl("b", 0x1C)
        # a 2-step square: 4 x period at ~1296 cycles (SOUND 1,1 law [C])
        for v in (126, 252, 126, 0) * 4:
            m.pia1.write_data("a", v)
            m.cpu.cycles += 1296
        so.detach()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.wav")
            n = so.to_wav(path, sample_rate=22050)
            with wave.open(path) as w:
                self.assertEqual(w.getnchannels(), 1)
                self.assertEqual(w.getsampwidth(), 2)
                self.assertEqual(w.getframerate(), 22050)
                frames = w.getnframes()
                raw = w.readframes(frames)
            # ~4*4*1296 cycles at 0.89 MHz = ~23ms
            self.assertAlmostEqual(frames / 22050, 0.023, delta=0.004)
            self.assertGreater(n, 0)
            # gated DAC: audible square content [C gate law]
            peak = 0
            for i in range(0, len(raw), 2):
                v = int.from_bytes(raw[i:i+2], "little", signed=True)
                peak = max(peak, abs(v))
            self.assertGreater(peak, 20000)

    def test_cb2_gate_mutes_dac(self):
        m = make_machine()
        so = SoundOut()
        so.attach(m)
        m.pia1.a_ctrl = 0x04
        # CB2 low (b3=1 set/reset, b4=0): the DAC pattern must NOT
        # reach the output [C gate law]
        m.pia1.write_ctrl("b", 0x08)
        for v in (126, 252, 126, 0) * 4:
            m.pia1.write_data("a", v)
            m.cpu.cycles += 1296
        so.detach()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.wav")
            so.to_wav(path, sample_rate=22050)
            with wave.open(path) as w:
                raw = w.readframes(w.getnframes())
            samples = [int.from_bytes(raw[i:i+2], "little", signed=True)
                       for i in range(0, len(raw), 2)]
            # flat line: no variation (the DAC square is gated out) [C]
            self.assertLess(max(samples) - min(samples), 2000)

    def test_pb1_one_bit_mix(self):
        m = make_machine()
        so = SoundOut()
        so.attach(m)
        m.pia1.a_ctrl = 0x04
        m.pia1.b_ctrl = 0x04                  # B data mode
        # PB1 toggling with the DAC GATED OFF: the 1-bit source is
        # independent of the mux [C 6809.org.uk]
        for _ in range(8):
            m.pia1.write_data("b", 0x02)
            m.cpu.cycles += 2000
            m.pia1.write_data("b", 0x00)
            m.cpu.cycles += 2000
        so.detach()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.wav")
            so.to_wav(path, sample_rate=22050)
            with wave.open(path) as w:
                raw = w.readframes(w.getnframes())
            samples = [int.from_bytes(raw[i:i+2], "little", signed=True)
                       for i in range(0, len(raw), 2)]
            # a square wave: significant swing in BOTH directions
            # around the DC-removed midpoint [S level law]
            self.assertGreater(max(samples), 10000)
            self.assertLess(min(samples), -10000)
            self.assertGreater(max(samples) - min(samples), 20000)


class TestSoundEdge(unittest.TestCase):
    """Edge: to_wav with no recorded events -> valid silent WAV [S]."""

    def test_to_wav_silent(self):
        import tempfile, os
        from dragon.sound import SoundOut
        so = SoundOut()
        path = tempfile.mktemp(suffix=".wav")
        try:
            so.to_wav(path)
            with wave.open(path, "rb") as w:
                self.assertEqual(w.getnchannels(), 1)
                self.assertEqual(w.getframerate(), 44100)
                self.assertEqual(w.getnframes(), 0)
        finally:
            if os.path.exists(path):
                os.remove(path)


class TestRomPeripherals(unittest.TestCase):
    """One boot: SOUND 1,1 DAC pattern, JOYSTK pots, PRINT#-2 capture."""

    def test_sound_joystick_printer(self):
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        so = SoundOut()
        so.attach(m)
        js = Joystick(right_x=20, right_y=30, left_x=40, left_y=50)
        js.attach(m)
        cap = PrinterCapture()
        cap.attach(m)

        # --- SOUND 1,1: repeating 4-step DAC pattern [C]
        n0 = len(so.times)
        m.type_line("SOUND 1,1\r")
        m.run_frames(30)
        vals = list(so.values)[n0:]
        self.assertGreater(len(vals), 16)
        # steps are ~1296 cycles apart, pattern 31,63,31,0 repeating
        self.assertEqual(set(vals), {0, 31, 63})
        self.assertEqual(vals[:8], [31, 63, 31, 0, 31, 63, 31, 0])
        gaps = {t1 - t0 for t0, t1 in zip(so.times[n0:n0 + 8],
                                          so.times[n0 + 1:n0 + 9])}
        # [C] loop body = ~1296 cycles; with true 60 Hz frames (S7 SAM
        # contention law) a VSYNC IRQ handler can land inside one step
        # and add its ~74 cycles there, exactly as on real hardware.
        plain = [g for g in gaps if abs(g - 1296) <= 40]
        self.assertTrue(plain, gaps)
        for g in gaps:
            self.assertTrue(abs(g - 1296) <= 40 or 1296 < g < 1296 + 200, g)

        # --- JOYSTK: PRINT returns the pot values [C]
        m.type_line("PRINT JOYSTK{8}0{9};JOYSTK{8}1{9};"
                     "JOYSTK{8}2{9};JOYSTK{8}3{9}\r")
        m.run_frames(30)
        scr = m.screen_string()
        self.assertIn(" 20  30  40  50", scr.replace("\n", " "))

        # --- PRINT#-2: printer capture [C]
        m.type_line("PRINT{3}-2,{2}HELLO{2}\r")
        m.run_frames(40)
        self.assertIn(b"HELLO\r", bytes(cap.data))
        so.detach()
        js.detach()
        cap.detach()


class TestSnapshotRom(unittest.TestCase):
    """One boot: snapshot mid-session, diverge, restore, replay must
    reproduce the same RAM state."""

    def test_snapshot_replay(self):
        m = make_machine()
        m.run_frames(BOOT_FRAMES)
        m.type_line("A{-}7:PRINT A\r")
        m.run_frames(10)
        st = snapshot.save(m)
        # diverge: keep running, then restore
        m.run_frames(30)
        ram_before = bytes(m.ram)
        pc_before = m.cpu.pc
        snapshot.load(m, st)
        m.run_frames(30)
        self.assertEqual(bytes(m.ram), ram_before)
        self.assertEqual(m.cpu.pc, pc_before)
        self.assertIn(" 7", m.screen_string())


if __name__ == "__main__":
    unittest.main()
