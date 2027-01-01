# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
import os
import subprocess
import sys
import unittest


class TestTraceConformance(unittest.TestCase):
    def test_first_50_pcs_match(self):
        if not os.path.exists("/opt/homebrew/bin/xroar"):
            self.skipTest("xroar not installed")
        proc = subprocess.run(
            [sys.executable, os.path.join(os.path.dirname(__file__), "..", "tools", "compare_trace.py")],
            capture_output=True, text=True, timeout=60,
            cwd="/Users/andrewchristison/Dragon32",
            env={"PYTHONPATH": "/Users/andrewchristison/Dragon32"},
        )
        self.assertIn("match", proc.stdout)


if __name__ == "__main__":
    unittest.main()