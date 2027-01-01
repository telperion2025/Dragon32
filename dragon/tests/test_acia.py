# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: Dragon 64 RS-232 — MOS 6551 ACIA tests.

White-box register/timing/IRQ law tests, plus a real-ROM acceptance:
the D64 32K-mode BASIC's own serial-printer path.  PRNFLG at $03FF
[ECBOEM.SA equ] routes TXLPCH's PRNSEL to ZOUTHS, which polls
RSSTAT bit4 and writes RSTXD [C source law] — so `POKE 1023,1` +
`PRINT#-2 "..."` exercises the real driver against our ACIA.
"""

import base64
import os
import unittest

from dragon.acia import ACIA6551
from dragon.machine import DragonMachine

HERE = os.path.dirname(__file__)
ROM1_B64 = os.path.join(HERE, "..", "..", "roms", "d64_1.rom.b64")
ROM2_B64 = os.path.join(HERE, "..", "..", "roms", "d64_2.rom.b64")


def make_d64():
    def dec(p):
        with open(p, "rb") as f:
            return base64.b64decode(b"".join(f.read().split()))
    return DragonMachine(dec(ROM1_B64), ram_size=0x10000,
                         rom2=dec(ROM2_B64))


class TestAciaRegisters(unittest.TestCase):
    def test_reset_status(self):
        a = ACIA6551()
        # TX empty at idle, no RX, no carrier/dataset, no IRQ
        self.assertEqual(a.read_status(), 0x10 | 0x20 | 0x40)

    def test_tx_double_buffered_law(self):
        a = ACIA6551()
        a.write_control(0x0A)  # 2400 baud [S table]
        a._now = 0
        a.write_data(0x41)
        self.assertFalse(a.tx_empty())          # holding register full
        self.assertEqual(a.read_status() & 0x10, 0x00)
        a.step(8)                              # holding -> shift move
        self.assertTrue(a.tx_empty())           # ready for the next byte
        self.assertTrue(a.shifting())           # still on the wire
        self.assertEqual(a.capture, [0x41])
        self.assertEqual(a.read_status() & 0x10, 0x10)
        # the ROM's poll-then-write driver never waits a byte-time [C]
        a.write_data(0x42)
        a.step(16)
        self.assertEqual(a.capture, [0x41, 0x42])

    def test_rx_law(self):
        a = ACIA6551()
        self.assertEqual(a.read_status() & 0x08, 0x00)
        a.host_send(0x5A)
        self.assertEqual(a.read_status() & 0x08, 0x08)  # RX full
        self.assertEqual(a.read_data(), 0x5A)
        self.assertEqual(a.read_status() & 0x08, 0x00)  # popped

    def test_rx_overrun(self):
        a = ACIA6551()
        a.host_send(1)
        a.host_send(2)  # clobbers the register, latches overrun [S]
        self.assertTrue(a.rx_overrun)
        self.assertEqual(a.read_status() & 0x04, 0x04)
        self.assertEqual(a.read_data(), 2)
        self.assertFalse(a.rx_overrun)  # cleared by the data read

    def test_irq_law(self):
        a = ACIA6551()
        # RX IRQ: level while RX full AND DTR set [C ZINHST/INTWDG law]
        a.host_send(0x33)
        self.assertFalse(a.irq_active())       # DTR clear
        a.write_command(0x01)                  # DTR
        self.assertTrue(a.irq_active())
        self.assertEqual(a.read_status() & 0x80, 0x80)
        a.read_data()
        self.assertFalse(a.irq_active())
        # TX IRQ state: one-shot at the holding->shift transfer,
        # RTS-gated, retired by the status read (or a data write) [S]
        a.write_command(0x02)                  # RTS
        a._now = 0
        a.write_data(0x42)
        self.assertFalse(a.irq_active())       # transfer hasn't happened
        a.step(8)
        self.assertTrue(a.irq_active())        # transfer done -> one-shot
        a.read_status()
        self.assertFalse(a.irq_active())       # retired by the read
        self.assertEqual(a.capture, [0x42])


class TestMachineAcia(unittest.TestCase):
    def test_d64_registers_on_bus(self):
        m = make_d64()
        self.assertEqual(m.read(0xFF05) & 0x10, 0x10)  # TX empty
        m.write(0xFF07, 0x1A)  # control
        m.write(0xFF06, 0x01)  # DTR
        self.assertEqual(m.acia.control, 0x1A)
        self.assertEqual(m.acia.command, 0x01)
        m.acia.host_send(0x77)
        self.assertTrue(m.acia.irq_active())   # chip state (status b7)
        self.assertFalse(m.cpu.irq_line)       # pin NOT wired to 6809 [S]
        self.assertEqual(m.read(0xFF04), 0x77)
        self.assertFalse(m.acia.irq_active())   # popped by the data read

    def test_d32_has_no_acia(self):
        from dragon.tests.test_boot import make_machine
        m = make_machine()
        self.assertIsNone(m.acia)
        # reads fall through to the map-0 ROM mirror law [S]
        self.assertEqual(m.read(0xFF05),
                         m.rom[(0xFF05 - 0x8000) & 0x3FFF])


class TestSerialPrintAcceptance(unittest.TestCase):
    """Real ROM: PRNFLG=$03FF routes the printer to the 6551 [C]."""

    def test_print_to_serial(self):
        m = make_d64()
        m.run_frames(120)
        self.assertIn("OK", m.screen_string())
        m.type_line("POKE 1023,1\r")
        m.type_line("PRINT{3}-2,{2}RS232{2}\r")
        m.run_frames(10)
        # the ROM's ZOUTHS wrote each byte into our TX capture [C]
        self.assertEqual(bytes(m.acia.capture), b"RS232\r")


if __name__ == "__main__":
    unittest.main()
