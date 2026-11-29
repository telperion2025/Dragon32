# S5 — Peripherals notes (sound, joystick, printer, snapshots)

Stage goal (design spec): 6-bit DAC sound, joystick comparators,
Centronics printer port (file capture), versioned state snapshots
with the ROM pinned as SHA-256.  Status: **complete**
(dragon/sound.py, joystick.py, printer.py, snapshot.py; tests in
dragon/tests/test_s5.py).

Confidence marks: [C] confirmed against real-ROM execution traces,
[S] datasheet/cross-reference supposition, [TBD] open for S7.

## Sound law [C]

Probed with write-tracers on PIA1 A ($FF20) while the real ROM ran
`SOUND 1,1`:

- SOUND writes the 6-bit DAC (PIA1 A bits PA2-PA7) with a repeating
  4-step pattern: raw bytes 126, 252, 126, 0 (DAC values 31, 63,
  31, 0) at ~1296-cycle intervals.  That is the ROM's tone
  generator: ~5184-cycle period ≈ 172 Hz for SOUND 1 (pitch 1 =
  lowest tone; the pattern is a 4-step approximation of a square
  wave, not the cassette sine table).
- PIA1 PB1 is the second, 1-bit sound source; PB writes are
  recorded by SoundOut — **mixed into the WAV since S7** (see
  docs/dragon32/s7-conformance-notes.md).
- The analogue mix (MC14529 mux + PB1 1-bit node, AC-coupled) is
  [TBD S7]; the WAV synth subtracts the DC midpoint instead.

`SoundOut` chains onto any existing PIA1 A listener (e.g. cassette
TapeOut) rather than replacing it.

## Joystick law [C] — the hard-won one

The ROM's JOYSTK routine (mux setup at $BD41, SAR loop
$BD5F-$BD7F, comparator read `TST $FF00` at $BD67, `BMI` at
$BD6A):

1. Successive approximation, NOT timing: B starts at $80 (DAC bit
   5), a mask starts at $40 and halves per step (6 steps, masks
   $40-$02).  After the DAC write the ROM reads PA7 and does
   `ADDB ,S` (PA7=1) or `SUBB ,S` (PA7=0) where S points at the
   stored mask.  The final raw byte is `LSRB`-ed twice (= DAC value).
2. The whole SAR pass repeats until two consecutive passes agree
   (outer loop $BD77-$BD7F, compare with the previous result at
   -1,X, retry counter at 1,X): ~10 passes per channel observed.
3. **One JOYSTK evaluation sweeps all four mux channels** and
   caches the four results; later JOYSTK calls in the same
   statement (and later calls until something refreshes the cache)
   return cached values with zero port activity [C].
4. **Mux select = PIA0 ctrl bit 3 of each side** (values written:
   $FF01/$FF03 = 0x3C/0x34 and 0x3D/0x35; the four channel states
   differ in bit 3 of each ctrl byte — NOT in the set/pulse mode
   bits, which was this session's main debugging trap):
   - JOYSTK(0) right X  -> (a bit3, b bit3) = (0, 0)
   - JOYSTK(1) right Y  -> (1, 0)
   - JOYSTK(2) left  X  -> (0, 1)
   - JOYSTK(3) left  Y  -> (1, 1)
   Sweep order per call is channel 3,2,1,0 (reverse).
5. **Comparator law [C, verified end-to-end]: PA7 = 1 while DAC
   value <= pot value.**  With this law `PRINT JOYSTK(0..3)`
   returns the pot values exactly (pots 20/30/40/50 printed
   " 20  30  40  50").  No stick attached = 63 everywhere.
6. Fire buttons ground PA0/PA1 (shared with keyboard rows 0/1)
   [C port-tables]; modelled as held keys [S].

Verification run: `PRINT JOYSTK(0);JOYSTK(1);JOYSTK(2);JOYSTK(3)`
with pots mapped {(0,0):40, (1,0):30, (0,1):20, (1,1):10} printed
39, 29, 19, 9 — i.e. JOYSTK(0)=pot(0,0) etc., one less per the
old comparator convention; the shipped `dac <= pot` law removes
the off-by-one.

## Printer law [C]

- Dragon BASIC has **no LPRINT** (`LPRINT "X"` → ?SN ERROR [C]);
  printer output is `PRINT#-2,<expr>` and LLIST.
- Character data goes to **PIA0 PB ($FF02)** (shared latch with
  keyboard columns), strobe is **PIA1 PA1** ($FF20 bit 1): the ROM
  writes $FF20=2 (strobe) then $FF20=0 around every character.
  Observed: 'W' (0x57) written to $FF02, then $FF20=2/0.
- PIA1 PB0 is !BUSY; our PIA1 B latch idles 0 = not busy and the
  ROM never stalls.
- `PrinterCapture` captures a PB byte when a $FF20 bit-1 strobe
  follows within 200 cycles (keyboard scan writes never have a
  strobe), optionally flushing to a file on detach.

## Snapshots

`dragon/snapshot.py`: JSON-serialisable dict, `version: 1`, ROM
pinned by SHA-256 digest (mismatch raises on load), RAM base64.
Covers CPU (cc/a/b/dp/x/y/u/s/pc, IRQ/FIRQ/NMI lines, pending
NMI, CWAI/SYNC wait flag, cycle counter), SAM, both PIAs,
keyboard held keys, frame counter and frame boundary.
Attachments (cassette, sound, joystick, printer) are external:
detach before saving [S].  Verified: snapshot → 30 frames of
divergence → restore → replay reproduces identical RAM and PC.

## Probe lessons (this session)

- The ROM reads $FF00 for BOTH the keyboard scan and the joystick
  comparator; filter traces by PC ($BD6A = comparator) or you will
  read keyboard-scan state changes as mux switches.
- PIA ctrl decode trap: 0x34/0x35 have bit 3 CLEAR and bit 4 SET;
  0x3C/0x3D have both set.  The channel selector is bit 3, not the
  set/pulse mode bits.
- The comparator sees pulse-mode ctrl values too; do not decode
  CA2/CB2 as "pulse = low": all four channel states read back
  pulse-mode bits, only bit 3 distinguishes them.
- type_line: `#` = {3} (SHIFT+3), `=` = {-} (SHIFT+-), `*` = {}
  shifted `:`, `(`/`)` = {8}/{9}, `"` = {2}.
