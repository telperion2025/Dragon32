# S7 — Conformance notes

Stage goal (design spec): XRoar trace comparison, golden boot logs,
Tkinter frontend (`python3 -m ui.tk_frontend`), Monitor window, full
regression.  Status: **conformance harness + golden boot lock +
frontend on OUR core in place** (tools/trace_ours.py,
tools/compare_trace.py, dragon/tests/test_conformance.py +
golden/, dragon/frontend.py + ui/tk_frontend.py rewritten,
dragon/tests/test_frontend.py); remaining S7 items at the bottom.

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

## The golden log format lesson [C]

The first committed golden file was plain text (~500 KB for 100k
PCs) and **silently truncated to 64,000 bytes (12,800 PCs) in
transit** — the file-delivery read limit.  A truncated golden is
worse than none: the lock "passed" against a short stream.  The
golden is now stored zlib+base64 (`d32_boot_pcs_100k.txt.z`, ~2 KB,
round-trips exactly) with the raw-stream md5 pinned inside the
loader (`GOLDEN_MD5`) so any future truncation or corruption fails
loudly.

## Frontend on OUR core (S7)

`python3 -m ui.tk_frontend` now drives the from-scratch machine
layer (DragonMachine + m6809 + VDG framebuffer + real matrix),
NOT the vendored DragonPy (its GUI remains via `python3 -m
dragon32`, oracle only).  Layer law:

- `dragon/frontend.py` — all logic, importable headless (the
  sandbox Python has no tkinter at all, which forced this split):
  md5-pinned ROM loading (d32 / `--d64` dual-ROM), host-key →
  Dragon-matrix mapping (letters unshifted [C ROM caps law],
  shifted-punctuation table, Return/BREAK/arrow keysyms), the
  60 Hz pacing law (one machine frame per ~17 ms tick [C frame
  law]), monitor snapshots and hex dumps.
- `ui/tk_frontend.py` — thin Tk shell: PhotoImage.put bulk-row
  redraw at 30 Hz, KeyPress/KeyRelease through the matrix,
  Monitor window (regs + IRQ lines + VDG mode, Pause/Step/
  Reset, hex peek at an address).  tkinter is imported lazily
  inside the class/main so the module imports without a display
  (smoke-tested in-sandbox).
- `dragon/tests/test_frontend.py` — 14 headless tests: key-map
  law, matrix pipeline, pacing, monitor, ROM pinning, end-to-end
  "PRINT 9" typed through the frontend's own key path, and the
  headless import of the shell module.

The GUI itself could not be run in-sandbox (no display, no
tkinter); its first live run is on Andrew's Mac, alongside the
XRoar comparison.

## RS-232: the 6551 ACIA (S7)

`dragon/acia.py` (ACIA6551) replaces the S6 TXRDY-only stub; the
machine mounts it on rom2 (D64) machines at $FF04-$FF07, stepping
it per instruction.  Register/command/status law per the vendored
source [C] and the datasheet [S].  **ROM-driven acceptance [C]:**
in 32K-mode BASIC, `POKE 1023,1` sets PRNFLG ($03FF, ECBOEM.SA)
which routes the printer through ZOUTHS — `PRINT#-2 "RS232"`
delivers exactly `RS232\r` into the TX capture, byte for byte
through the ROM's own poll-then-write driver.

Two laws the storm trace settled [S, both load-bearing]:

- **TX is double-buffered**: status b4 means the HOLDING register
  is empty.  A written byte occupies it for only a few cycles
  (holding → shift transfer, HOLD_CYCLES=8 [S]) and then b4 reads
  1 again while the byte is still shifting; the capture fires at
  the transfer.  Modelling b4 as "shift register done" (the first
  attempt) stalls the ROM driver: ZOUTHS never waits a byte-time
  [C].
- **The ACIA IRQ pin is NOT wired to the 6809 on the Dragon 64.**
  INTWDG's "interrupt from 6551?" is a POLL of status b7, not
  proof of wiring.  Proof by counterfactual: with the pin wired,
  the TX one-shot (the $0A init command has RTS set) IRQ-storms
  through the 32K-mode handler ($9D3D, the D32 VSYNC law, which
  never reads RSSTAT) exactly as it stormed our first build —
  RTI lands straight back into the interrupt.  The chip's
  interrupt state stays readable in b7 (level: RX full + DTR;
  one-shot: TX transfer with RTS set, retired by a status read or
  a data write [S]).

RX path: `machine.acia.host_send(byte)` delivers a byte to the
Dragon (RX-full + DTR handshake = the ZINHST law [C]); overrun
latches until the data register is read [S].  Snapshots carry an
additive `acia` key next to `rom2_sha256` (version stays 1).

## PB1 1-bit audio + the CB2 DAC gate (S7)

`SoundOut` now mixes the second sound source into the WAV.  The
laws, from the same hardware page as port-tables [C] plus a live
ROM trace [C]:

- **CB2 gates the DAC path** [C: "CB2 enables the analogue audio
  output from side Y of the analogue multiplexer"].  The ROM's
  own SOUND routine drives PIA1 B ctrl $3F (CRB b3=1 set/reset
  mode, b4=1 → CB2 high) for exactly the tone's duration, then
  restores $37 — observed as the only two B-ctrl writes around
  the DAC pattern.  Boot leaves b_ctrl=$37: the DAC is muted
  until a program raises CB2.  Old behaviour (ungated DAC) would
  have made silence impossible; the gate is why the old synth
  could happily invent tones the hardware never outputs.
- **PB1 is an independent 1-bit source** [C: "PB1 as an output
  provides a single-bit sound source independent of the analogue
  multiplexer"]: it sums onto the sound node regardless of CB2.
  Contribution level [S]: a full-scale step (1-bit DAC: low = 0,
  high = 63, clamped after summing with the gated DAC).

`to_wav` synthesizes per-sample
`level = min(63, (dac if CB2 high else 0) + 63*PB1)`, hold-value
steps, then the existing fixed-midpoint AC coupling.  SoundOut
records B ctrl writes (wrapping `pia1.write_ctrl`) and latches
the initial DAC/PB1/CB2 levels at attach.  Tests: gate law
(muted vs. enabled DAC square), PB1-only square with the DAC
gated off, and the ROM SOUND acceptance (the ROM raises CB2
itself, so it survives the gate unchanged) — dragon/tests/
test_s5.py.

## Results

- Golden boot stream captured [C]: 100,000 PCs from reset
  ($B3B4 → 32K-mode init … keyscan loop), ~20 k instr/frame-boot
  region; replay-identical.
- **SAM video-contention flat factor done [S]**: the SAM display
  interleave gives the 6809 e = T/4 during display fetches
  (0.894886 MHz), so a 60 Hz frame now budgets 262×228/4 = 14934
  e-cycles instead of the full 59736 T (the old law ran the CPU 4×
  fast per frame with FS edges at 15 Hz).  Consequences: the
  frontend's one-frame-per-17ms tick is now genuinely real-time;
  the golden 100k-PC boot stream is unchanged (VSYNC IRQ not yet
  enabled that early); the SOUND step-gap test now also admits one
  ~1370-cycle gap where the VSYNC handler lands inside a step, as
  on real hardware; ACIA clock_hz = FRAME_CYCLES*60 now evaluates
  to the true 0.89 MHz e-clock.  Per-mode exactness stays [TBD]
  for the live XRoar comparison.
- **S7 adversarial fuzz campaign done [C]**: per Andrew's "Test,
  Edge test, fix. Repeat 100 times" directive, a white-box
  edge-hardening pass over core, machine and ROM layers (GUI and
  live XRoar excluded, they need Andrew's Mac).  Core fixes, all
  traced to 6809 family law [C] and locked by new tests:
  (1) illegal indexed postbytes (modes 7/A/E) decode as `,R` via
  `_illegal_indexed` instead of raising; (2) EXG/TFR undefined
  register codes (6,7,C-F) are no-transfer no-crash; (3) **MUL carry
  is bit 7 of the LOW byte of the product** (real datasheet bug:
  we had bit 15); (4) DAA third arm: +0x60 also when A>$8F AND
  low-adjust (A=$99 with H → $FF C=1).  Machine fix: the full
  traced Dragon shift law [C, PRINT{k} echo probe through the
  real ROM]: SHIFT+1..9 = ! " # $ % & ' ( ), SHIFT+0 and SHIFT+@
  type nothing, SHIFT+, . - ; : / = < > = + * ?; type_line gains
  the `_CHAR_SHIFT_KEY` auto-shift map and the frontend
  `_HOST_SHIFTED` map was rewritten to the same law.  Fuzz
  coverage clean: random-opcode trials zero crashes, SAM register
  fuzz, snapshot+step determinism, ACIA register fuzz, VDG edge
  render, frame bookkeeping exact (10 frames = 149342 e-cycles).
- **S7 fuzz round 2 (2026-12-05) done**: two edge-hardening fixes.
  (1) **Machine reset law [C MC6821]**: the RESET line resets the
  CPU AND both PIAs; `DragonMachine.reset()` added (ctrl/DDR/data
  regs + C1 flags cleared), the GUI Reset button rewired from
  `cpu.reset()` to it.  RAM survives (warm start: the re-boot goes
  straight to OK, no sign-on — verified on the real ROM), SAM
  latches survive [S] (no reset input).  Locked by
  TestMachineReset (300-frame random PIA storm, then reset, then
  warm boot).  (2) `SoundOut.to_wav` with no recorded events now
  writes a valid silent WAV instead of raising (user saving before
  any sound); locked by TestSoundEdge.  Verified clean, no fixes
  needed: cassette codec edge sweep (empty/tiny/malformed inputs,
  50 random block round-trips), TapeIn pathological event streams,
  D64 map-1 boundary fuzz (16 edge addresses x map type x 64K
  option x PB2 ROM select + 2000-address random sweep, zero
  crashes, vector region always ROM), interrupt-storm fuzz (NMI,
  VSYNC IRQ while typing, 200 CART FIRQ assert/release cycles —
  survives and stays deterministic; the FIRQ derail into RAM is
  the faithful zero-stub law), snapshot determinism, keyboard
  full-matrix ghosting.
- Suites: 85 dragon tests + 94 m6809 tests green with the ACIA,
  frontend, PB1-mix, full VDG-mode, SAM-contention and fuzz-harden
  layers in place (1 sandbox error: TestCasMount needs the binary
  .cas, not connector-transportable; green on Andrew's Mac).

## Remaining S7 items [TBD]

- Live XRoar run on Andrew's Mac to establish the current match
  length (sandbox cannot run XRoar), plus the first live run of
  the rewritten Tk frontend (needs a display; sandbox has none).
