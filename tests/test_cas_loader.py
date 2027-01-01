# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
import os
import queue
import unittest

from dragon32.core.machine import Machine
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32PeripheryUnittest
from dragon32.cas_loader import load_cas, parse_cas


class TestCasLoader(unittest.TestCase):
    def test_parse_cas(self):
        path = "/tmp/scratchpad/cassette.cas"
        if not os.path.exists(path):
            self.skipTest("no cassette.cas")
        data = open(path, "rb").read()
        filename, blocks, exec_addr = parse_cas(data)
        self.assertEqual(filename.strip() if filename else None, "TEST")
        self.assertTrue(len(blocks) >= 1)

    def test_load_cas(self):
        path = "/tmp/scratchpad/cassette.cas"
        if not os.path.exists(path):
            self.skipTest("no cassette.cas")
        cfg = Dragon32Cfg({
            "verbosity": None, "display_cycle": False, "trace": None,
            "bus_socket_host": None, "bus_socket_port": None,
            "ram": None, "rom": None, "max_ops": None, "use_bus": False,
        })
        m = Machine(cfg, Dragon32PeripheryUnittest, None, queue.Queue())
        filename, exec_addr = load_cas(m, path)
        self.assertEqual(filename.strip(), "TEST")


if __name__ == "__main__":
    unittest.main()