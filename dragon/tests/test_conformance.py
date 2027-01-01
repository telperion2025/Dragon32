# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: conformance and regression locks.

Golden boot log: the first 100,000 instruction PCs of a cold D32
boot on the real ROM, captured from this emulator (tools/
trace_ours.py) and committed.  The test replays the boot and
demands an identical stream: any change in core semantics, bus
law, PIA/SAM behaviour or reset sequencing shows up here even if
every other suite happens to stay green.

The XRoar cross-check (live oracle, first divergence = IRQ
delivery timing [C m6809-port-notes]) runs on a machine with
XRoar installed via tools/compare_trace.py; it cannot run in CI
or the sandbox, hence this golden lock for regression, and that
script for conformance.
"""

import base64
import os
import unittest

from dragon.machine import DragonMachine

HERE = os.path.dirname(__file__)
GOLDEN = os.path.join(HERE, "golden", "d32_boot_pcs_100k.txt.z")
ROM_B64 = os.path.join(HERE, "..", "..", "roms", "d32.rom.b64")
ROM_MD5 = "3420b96031078a4ef408cad7bf21a33f"

N_GOLDEN = 100000
GOLDEN_MD5 = "cef8b20ba3903bfd0c7f9ca8aa2edfad"


def _load_golden():
    """The golden stream is stored zlib+base64: the plain-text form
    is ~500 KB and silently truncates at tooling limits [C lesson],
    the compressed blob is ~2 KB and round-trips exactly."""
    import base64
    import hashlib
    import zlib
    with open(GOLDEN) as f:
        raw = zlib.decompress(base64.b64decode(f.read())).decode()
    assert hashlib.md5(raw.encode()).hexdigest() == GOLDEN_MD5
    return raw.split("\n")


def _make_machine():
    import hashlib
    with open(ROM_B64, "rb") as f:
        rom = base64.b64decode(b"".join(f.read().split()))
    assert hashlib.md5(rom).hexdigest() == ROM_MD5, "unexpected ROM image"
    return DragonMachine(rom)


class TestGoldenBoot(unittest.TestCase):
    def test_boot_pc_stream_unchanged(self):
        golden = _load_golden()
        self.assertEqual(len(golden), N_GOLDEN)
        m = _make_machine()
        for i, expect in enumerate(golden):
            got = "%04x" % m.cpu.pc
            self.assertEqual(got, expect,
                             "boot stream diverged at instruction %d: "
                             "golden=%s ours=%s" % (i, expect, got))
            m.step()


if __name__ == "__main__":
    unittest.main()
