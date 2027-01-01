# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
import queue
import unittest

from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32PeripheryUnittest
from dragon32.core.machine import Machine


class TestDragon32Acceptance(unittest.TestCase):
    def setUp(self):
        cfg = Dragon32Cfg({
            "verbosity": None,
            "display_cycle": False,
            "trace": None,
            "bus_socket_host": None,
            "bus_socket_port": None,
            "ram": None,
            "rom": None,
            "max_ops": None,
            "use_bus": False,
        })
        self.q = queue.Queue()
        self.machine = Machine(cfg, Dragon32PeripheryUnittest, None, self.q)
        self.cpu = self.machine.cpu
        self.periphery = self.machine.periphery
        self.periphery.setUp()
        self.cpu.test_run(start=self.cpu.program_counter.value, end=cfg.STARTUP_END_ADDR)

    def _run_until_OK(self, OK_count=1, max_ops=200000):
        existing = 0
        for i in range(max_ops):
            self.cpu.get_and_call_next_op()
            lines = self.periphery.output_lines
            if lines and lines[-1] == "OK":
                existing += 1
            if existing >= OK_count:
                return i
        raise AssertionError("did not reach OK")

    def test_boot_screen(self):
        screen = self.periphery.striped_output()
        self.assertIn("(C) 1982 DRAGON DATA LTD", screen)
        self.assertIn("16K BASIC INTERPRETER 1.0", screen)
        self.assertIn("(C) 1982 BY MICROSOFT", screen)
        self.assertIn("OK", screen)

    def test_print_9(self):
        self.periphery.add_to_input_queue("PRINT 9\r")
        self._run_until_OK()
        screen = self.periphery.striped_output()
        self.assertIn("PRINT 9", screen)
        self.assertIn("9", screen)


if __name__ == "__main__":
    unittest.main()
