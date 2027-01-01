# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
import os
import queue
import unittest

from dragon32.core.machine import Machine
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32PeripheryUnittest
from dragon32.cas_loader import load_cas


class TestGameLoad(unittest.TestCase):
    def test_load_sorcerer(self):
        path = "resources/Cassette_games/Sorcerer Of Claymorgue Castle (1983)(Adventure International UK)[!].cas"
        if not os.path.exists(path):
            self.skipTest("game cas missing")
        cfg = Dragon32Cfg({
            "verbosity": None, "display_cycle": False, "trace": None,
            "bus_socket_host": None, "bus_socket_port": None,
            "ram": None, "rom": None, "max_ops": None, "use_bus": False,
        })
        m = Machine(cfg, Dragon32PeripheryUnittest, None, queue.Queue())
        per = m.periphery
        per.setUp()
        m.cpu.test_run(start=m.cpu.program_counter.value, end=cfg.STARTUP_END_ADDR)
        filename, exec_addr = load_cas(m, path)
        self.assertEqual(filename.strip(), "ADVENT")
        # run a bit without crashing
        for _ in range(10000):
            m.cpu.get_and_call_next_op()


if __name__ == "__main__":
    unittest.main()