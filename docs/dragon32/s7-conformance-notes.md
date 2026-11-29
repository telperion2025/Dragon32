# S7 — Conformance notes

Stage goal (design spec): XRoar trace comparison, golden boot logs,
full regression.  Status: **conformance harness + golden boot lock
in place** (tools/trace_ours.py, tools/compare_trace.py,
dragon/tests/test_conformance.py + golden/); remaining S7 items
listed at the bottom.

Confidence marks: [C] confirmed against real-ROM execution traces,
[S] supposition, [TBD] open.

## The conformance problem in two parts

XRoar cannot run in CI or the sandbox (no binary there), and the
pre-S7 compare tool hardcoded Andrew's Mac paths and traced the
**vendored DragonPy package** — the oracle comparing itself to
XRoar, with our own core out of the loop.  S7 splits the job:

1. **Conformance** (live oracle, on a machine with XRoar —
   Andrew's Mac): `tools/compare_trace.py` runs XRoar and OUR
   core on the same md5-pinned D32 ROM and diffs the PC streams.
   Graceful SKIP (exit 2) when no XRoar binary is found, so it
   can sit in any script.
2. **Regression lock** (everywhere, every suite run): a **golden
   boot log** of OUR emulator — the first 100,000 instruction
   PCs of a cold boot on the real ROM, committed at
   `dragon/tests/golden/d32_boot_pcs_100k.txt` — replayed by
   `test_conformance.py`, which demands a byte-identical stream.

The golden log is a conformance proxy: it locks reset sequencing,
core semantics, bus/SAM/PIA laws and frame/FS timing as one
stream; any semantic change to the machine or core shows up as a
divergence at an exact instruction index, with the offending
commit identifiable by bisection.  It costs ~0.2 s to verify.

## Harness laws

- `tools/trace_ours.py N` — one line per executed instruction of
  the dragon/ machine layer (m6809 core, never DragonPy):
  `pc| a=.. b=.. cc=.. dp=.. x=.. y=.. u=.. s=..`, PCs lowercase
  4-hex, matching the oracle line grammar so streams diff
  directly.  Steps through `machine.step()` (instruction + FS
  frame edges), so the trace reflects full machine timing, not a
  bare CPU loop.
- `tools/compare_trace.py [N]` (rewritten, portable):
  - XRoar via `XROAR_BIN` env or `shutil.which("xroar")`; SKIP
    with exit 2 if absent.
  - ROM: `DRAGON_ROM` env if set, else the committed base64 image
    decoded to a temp file (XRoar wants a real file; the temp is
    cleaned up).
  - XRoar's reset-vector fetch line (`fffe|`) is skipped to align
    with our reset trace [C, the pre-S7 behaviour].
  - Exit codes: 0 match, 1 mismatch (index + ±4 PC context
    printed), 2 skip, 3 tool error.
  - Harness verified in-sandbox against a fake XRoar replaying
    our own stream (match path) and a one-PC corruption (mismatch
    path) [C].
- Known divergence [C m6809-port-notes]: the first XRoar vs ours
  mismatch is expected at the first IRQ delivery point —
  interrupt timing differs between emulators.  The conformance
  signal is the length of the initial match, not a full-stream
  identity; a shrinking match length across commits = semantic
  regression.

## Results

- Golden boot stream captured [C]: 100,000 PCs from reset
  ($B3B4 → 32K-mode init … keyscan loop), ~20 k instr/frame-boot
  region; replay-identical.
- Suites: 51 dragon tests + 90 m6809 tests green with the new
  lock in place.

## Remaining S7 items [TBD]

- Live XRoar run on Andrew's Mac to establish the current match
  length (sandbox cannot run XRoar).
- Full 6551 ACIA serial I/O (current model: TXRDY-only stub [S]).
- PB1 1-bit audio mixing into the SoundOut WAV path.
- ALPHA_EXT / SG8 / SG12 / DMA VDG rendering (S3 deferrals).
- SAM video-contention penalty (flat factor first).
- Tkinter frontend currently drives the VENDORED DragonPy package
  (ui/tk_frontend.py); a frontend on dragon/ + a headless
  "Monitor window" are the last S7 deliverables.
