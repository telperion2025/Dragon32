#!/usr/bin/env python3
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: XRoar conformance cross-check, portable.

Compares the PC stream of a real XRoar run against OUR from-scratch
core on the same ROM.  XRoar is not available in CI or the sandbox,
so this tool SKIPS (exit 2) when no XRoar binary is found; run it on
a machine with XRoar installed (Andrew's Mac: `xroar` in PATH, or
set XROAR_BIN).

Known divergence [C m6809-port-notes]: the first mismatch is
expected at the first IRQ delivery point (interrupt timing differs
between emulators); a long initial match is the conformance signal.

Usage:
    python3 tools/compare_trace.py [N]
    XROAR_BIN=/path/to/xroar python3 tools/compare_trace.py [N]

Exit codes: 0 = match within N, 1 = mismatch (reported), 2 = XRoar
unavailable (skipped), 3 = tool error.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROM_B64 = os.path.join(ROOT, "roms", "d32.rom.b64")

PC_RE = re.compile(r"^([0-9a-f]{4})\|")

N_DEFAULT = 500


def find_xroar():
    xroar = os.environ.get("XROAR_BIN")
    if xroar and os.path.exists(xroar):
        return xroar
    return shutil.which("xroar")


def rom_file():
    """XRoar wants a real file: decode the committed base64 ROM to a
    temp file if no binary ROM is at hand."""
    rom_path = os.environ.get("DRAGON_ROM")
    if rom_path and os.path.exists(rom_path):
        return rom_path, None
    import base64
    with open(ROM_B64, "rb") as f:
        rom = base64.b64decode(b"".join(f.read().split()))
    tmp = tempfile.NamedTemporaryFile(suffix=".rom", delete=False)
    tmp.write(rom)
    tmp.close()
    return tmp.name, tmp.name  # caller cleans up


def xroar_pcs(xroar, rom, n):
    out = subprocess.run(
        [xroar, "-machine", "dragon32", "-extbas", rom,
         "-timeout", "1", "-trace"],
        capture_output=True, text=True, timeout=30)
    pcs = []
    for line in out.stdout.splitlines():
        m = PC_RE.match(line)
        if m:
            # skip the reset-vector fetch (fffe) to align with ours
            if not pcs and m.group(1) == "fffe":
                continue
            pcs.append(m.group(1))
            if len(pcs) >= n:
                break
    return pcs


def our_pcs(n):
    out = subprocess.run(
        [sys.executable, os.path.join(HERE, "trace_ours.py"), str(n)],
        capture_output=True, text=True, timeout=120, cwd=ROOT)
    if out.returncode != 0:
        print("our tracer failed:\n" + out.stderr, file=sys.stderr)
        sys.exit(3)
    return [PC_RE.match(l).group(1) for l in out.stdout.splitlines()
            if PC_RE.match(l)]


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else N_DEFAULT
    xroar = find_xroar()
    if xroar is None:
        print("SKIP: XRoar not found (install it or set XROAR_BIN).")
        sys.exit(2)
    rom, tmp = rom_file()
    try:
        xr = xroar_pcs(xroar, rom, n)
    finally:
        if tmp:
            os.unlink(tmp)
    ours = our_pcs(n)
    print("XRoar : %d PCs  head=%s" % (len(xr), xr[:5]))
    print("Ours  : %d PCs  head=%s" % (len(ours), ours[:5]))
    mismatch = None
    for i, (a, b) in enumerate(zip(xr, ours)):
        if a != b:
            mismatch = i
            break
    if mismatch is None:
        print("First %d PCs match." % min(len(xr), len(ours)))
        sys.exit(0)
    print("First mismatch at index %d: xroar=%s ours=%s"
          % (mismatch, xr[mismatch], ours[mismatch]))
    lo = max(0, mismatch - 4)
    print("context xroar:", xr[lo:mismatch + 4])
    print("context ours :", ours[lo:mismatch + 4])
    sys.exit(1)


if __name__ == "__main__":
    main()
