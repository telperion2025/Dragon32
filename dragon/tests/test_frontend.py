# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: frontend support layer tests (headless, no tkinter).

Covers dragon/frontend.py — the logic the Tkinter shell uses — plus
an import smoke test of ui/tk_frontend.py itself (tkinter is imported
lazily inside main(), so the shell module imports without a display).
"""

import os
import unittest

import dragon.frontend as core

HERE = os.path.dirname(os.path.abspath(__file__))


def make_booted_machine(frames=120):
    m = core.load_machine()
    m.run_frames(frames)
    return m


class TestLoadMachine(unittest.TestCase):
    def test_d32_loads(self):
        m = core.load_machine()
        self.assertEqual(len(m.ram), 0x8000)
        self.assertIsNone(m.rom2)

    def test_bad_rom_rejected(self):
        with self.assertRaises(ValueError):
            core.load_machine(rom_path=os.path.join(
                HERE, "..", "..", "LICENSE.GPLv3"))


class TestKeyEvents(unittest.TestCase):
    def test_letter_unshifted(self):
        self.assertEqual(core.key_events("a"), ["A"])
        self.assertEqual(core.key_events("A"), ["A"])

    def test_digit_and_space(self):
        self.assertEqual(core.key_events("9"), ["9"])
        self.assertEqual(core.key_events(" "), [" "])

    def test_shifted_punctuation(self):
        self.assertEqual(core.key_events('"'), ["SHIFT", "2"])
        self.assertEqual(core.key_events("#"), ["SHIFT", "3"])
        self.assertEqual(core.key_events("="), ["SHIFT", "-"])
        self.assertEqual(core.key_events("("), ["SHIFT", "8"])

    def test_specials_via_keysym(self):
        self.assertEqual(core.key_events("\r", "Return"), ["ENTER"])
        self.assertEqual(core.key_events("\x1b", "Escape"), ["BREAK"])
        self.assertEqual(core.key_events("", "Up"), ["UP"])
        self.assertEqual(core.key_events("", "Shift_L"), ["SHIFT"])

    def test_unmapped_ignored(self):
        self.assertEqual(core.key_events("é"), [])
        self.assertEqual(core.key_events("", "F1"), [])


class TestMatrixPipeline(unittest.TestCase):
    """The press/release path the Tk bindings drive."""

    def test_press_release_through_matrix(self):
        m = core.load_machine()
        names = core.key_events("R")
        core.press(m, names)
        # column 2 active-low, row 4 active-low (R = col 2, row 4)
        self.assertEqual(m.keyboard.rows_for_columns(0xFB), 0xEF)
        core.release(m, names)
        self.assertEqual(m.keyboard.rows_for_columns(0xFB), 0xFF)


class TestPacing(unittest.TestCase):
    def test_real_time_law(self):
        # one machine frame per tick = 60 Hz [C frame law]
        self.assertEqual(core.frames_per_tick(False), 1)
        self.assertEqual(core.frames_per_tick(True), 0)


class TestMonitor(unittest.TestCase):
    def test_snapshot_fields(self):
        m = core.load_machine()
        st = core.monitor_snapshot(m)
        self.assertEqual(st["pc"], 0xB3B4)  # reset vector, pre-step
        self.assertEqual(st["map_type"], 0)
        self.assertIn("ALPHA", st["vdg"])

    def test_monitor_text(self):
        m = make_booted_machine()
        txt = core.monitor_text(m)
        self.assertIn("PC=", txt)
        self.assertIn("VDG=", txt)

    def test_hex_dump(self):
        m = make_booted_machine()
        txt = core.hex_dump(m, 0x0400, rows=2)
        lines = txt.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("0400  "))
        # sign-on is on the screen page by now [C boot law]
        self.assertIn("D", lines[0].split("  ")[-1])


class TestTypingPipeline(unittest.TestCase):
    """End-to-end: the frontend's own key path types PRINT 9."""

    def test_print_9_via_frontend_keys(self):
        m = make_booted_machine()
        for ch in "PRINT 9\r":
            names = core.key_events(ch, "Return" if ch == "\r" else None)
            core.press(m, names)
            m.run_frames(3)
            core.release(m, names)
            m.run_frames(3)
        m.run_frames(30)
        self.assertIn("9", m.screen_string())


class TestShellImportsHeadless(unittest.TestCase):
    def test_ui_module_imports_without_display(self):
        import ui.tk_frontend as shell
        self.assertTrue(callable(shell.main))


if __name__ == "__main__":
    unittest.main()
