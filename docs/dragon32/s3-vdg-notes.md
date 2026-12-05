# S3 — VDG (MC6847) video decode notes

Stage goal: framebuffer rendering of all Dragon 32 display modes,
decoded from the emulated hardware state (SAM + PIA1 + RAM), no ROM
text-borrowing.  Status: **complete** (dragon/vdg.py, tests in
dragon/tests/test_vdg.py).

Confidence marks: [C] confirmed against real-ROM execution traces,
[S] datasheet/cross-reference supposition, [TBD] open for S7
(XRoar/MAME conformance).

## VDG wiring law [C]

Traced by watching $FF22 (PIA1 PB) and SAM writes while the real ROM
ran PMODE/SCREEN statements on clean pages.  Cross-reference:
eyalabraham/Dragon32-RPi-Bare-Metal vdg.c (matches exactly).

PIA1 PB ($FF22 write):
- PB3 = CSS (colour set; SCREEN 1,b leaves bit3 = b)
- PB4 = GM0 (also INT/EXT alpha select when PB7 = 0)
- PB5 = GM1
- PB6 = GM2
- PB7 = graphics enable (SCREEN e=1 sets it, e=0 clears)

Final pb after `SCREEN 1,1`: PMODE 0 → $B8, 1 → $C8, 2 → $D8,
3 → $E8, 4 → $F8; `SCREEN 1,0` gives the same minus bit 3.

GM = (PB6,PB5,PB4): 0 G1C, 1 G1R, 2 G2C, 3 G2R, 4 G3C, 5 G3R,
6 G6C, 7 G6R.  SAM V0-V2 mirror for the PMODE family (V=3,4,5,6,6);
V bits only matter when PB7=0: V=0 alpha int, V=0+PB4 alpha ext,
V=2 SG8, V=4 SG12, V=7 DMA [S].

Screen base law [C]: PMODE n,p → SAM offset p → base $600 × p
(p=1 $0600, p=2 $0C00, p=4 $1800; PMODE 1,4 = ?FC ERROR, buffer would
overflow top of RAM for that mode).

**Keyin law [C]**: the ROM's keyin rewrites the SAM V-bits + $FF22
DDR on every echoed character, restoring internal alpha + $0400
base.  Display state only persists while a program runs (no keyin).
After typing, the machine always settles to ALPHA_INT at $0400, so
tests assert buffer RAM and set pb/V/offset white-box from the [C]
values above.

## Buffer packing law [C]

From clean virgin-page PSET traces.  All modes are LINEAR; bit 7 is
the leftmost pixel of each byte; a 2-bit code c occupies bits
(7-2c, 6-2c).  The ROM's PSET x range is 0-255 and y range 0-191 in
every PMODE (x-pairs in the 128-wide modes, y-pairs in the 96-line
modes), which reproduces the manual's true-pixel grids:

| PMODE | mode  | grid     | PSET law (byte at base+)                  |
|-------|-------|----------|-------------------------------------------|
| 0     | G2R   | 128×96   | (y//2)*16 + x//16, bit 7-(x%16)//2        |
| 1     | G3C   | 128×96   | (y//2)*32 + x//8, code (x%8)//2           |
| 2     | G3R   | 128×192  | y*16 + x//16, bit 7-(x%16)//2             |
| 3     | G6C   | 128×192  | y*32 + x//8, code (x%8)//2                |
| 4     | G6R   | 256×192  | y*32 + x//8, bit 7-(x%8)                 |

Verified end-to-end: `PMODE 4,1:SCREEN 1,1:PSET(130,3)` writes $20 to
$0600+3*32+16 (bit 7-(130%8)=5), and the VDG render lights exactly
dot (130,3).

Geometry of the non-PMODE modes (datasheet [S]): G1C 64×64×2,
G1R 128×64×1, G2C 128×64×2 (all 1024/2048-byte buffers, 3-scanline
rows).

## Colour law [S]

2-bit code + 4*CSS: 0 green, 1 yellow, 2 blue, 3 red, 4 buff,
5 cyan, 6 magenta, 7 orange.  1-bit modes: on = buff (CSS1) /
green (CSS0), off = black.  Note a zero 2-bit code renders GREEN
(the graphics screen is never black in 4-colour modes).
Alpha: fg green/buff per CSS, bg black, INV = bit 6 inverts;
bit 7 in alpha = semigraphics cell (SG4 quadrants [S]).

## Implementation

- dragon/vdg.py: palette (index 0-8, GREEN=0 ... BLACK=8), mode_name
  [C], GEOMETRY table, render_graphics (linear decode + x/y scaling
  to 256×192), render_alpha (hand-redrawn 5×7 font for the 64 MC6847
  codes [S], INV, SG4), Frame class, stdlib PNG writer.
- dragon/machine.py: DragonMachine.framebuffer() and
  .vdg_mode_name() thin wrappers.
- tools/screenshot.py: boot → type a line → white-box PMODE state →
  PNG (parens typed via {8}/{9}, quotes via {2}).
- dragon/tests/test_vdg.py: mode table [C], per-mode packing laws,
  full-row decode, alpha glyph/INV, one ROM acceptance boot
  (BASIC PSET → RAM byte → rendered dot).

## Probe lessons (this session)

- The emulated display state is transient: assert RAM bytes, and
  for rendering set pia1.b_data / sam.vdg_mode / sam.display_offset
  white-box with the [C] values; sam.screen_base follows
  display_offset × $0200.
- type_line: ENTER must be typed as a literal `\r`; `{8}`/`{9}` are
  the shifted parens, `{2}` the shifted quote, `=`/`(`/`)` are not
  unshifted matrix keys.
- make_machine() does not run the boot frames; call
  run_frames(BOOT_FRAMES) first or the first typed characters are
  swallowed.
- Environment resets kill background nohup jobs: run long probes
  foreground under `timeout 280`.

## Open items

- ~~ALPHA_EXT, SG8/SG12/24, DMA render~~: implemented in S7 (see
  "S7 rendering laws" below).
- Alpha font glyph fidelity and 12-scanline row mapping: [S],
  to be compared against XRoar output in S7.
- ~~Frame timing remains flat FRAME_CYCLES (59736 = 4× real)~~:
  fixed in S7 — the SAM interleave flat factor is now modelled
  (dragon/machine.py): a real 60 Hz frame = 262×228 T of which the
  CPU gets e = T/4, so FRAME_CYCLES = 59736 // 4 = 14934 e-cycles.
  Per-mode exactness (graphics modes stealing differently, blanking
  credit) stays [TBD] for the live XRoar run.
- PPOINT semantics (code + 4*CSS) [TBD, not needed for VDG decode].


## S7 rendering laws (implemented)

Cross-referenced against eyalabraham/Dragon32-RPi-Bare-Metal vdg.c
(the same source that matched our S3 laws exactly) [S]:

- ALPHA_EXT (V=0, PB4=1): bit7=0 cells come from an external
  character ROM the Dragon 32 does not have, so they render blank
  [S, TBD vs XRoar]. bit7=1 cells are semigraphics-6: bit6 = C,
  bits 0-5 = 2x3 luminance grid (4x4-pixel subpixels, bit0 =
  upper-left, row-major) [S bit order, TBD vs XRoar]. Dragon
  quirk [C house design spec]: the colour bit shares a data line
  with semigraphics-enable, so only two foreground colours per
  set exist: standard-table index 2+C (blue/red), +4 when CSS1
  (magenta/orange).
- SG8 (V=2, 2048 B) / SG12 (V=4, 3072 B) / SG24 (V=6, 6144 B):
  32-byte rows of internal-alpha character codes; buffer row R
  shows k = 3/2/1 scan lines of the 8x12 cell, starting at
  (R*k) % 12; a full character needs its code repeated in
  4/6/12 consecutive rows. Cell decode = the ALPHA_INT law
  (SG4 quadrants with colour bits 4-6, else glyph + INV).
  [S datasheet + vdg.c; SAM scan values TBD vs XRoar]
- DMA (V=7, 6144 B): 256x192, 1 bit/pixel, 32 bytes per line,
  bit 7 = leftmost, on = buff (CSS1) / green (CSS0) [S].
- All five modes are white-box tested in
  dragon/tests/test_vdg.py (TestAlphaExt, TestSgExt, TestDma);
  the byte laws are [S]-grade until the live XRoar run.
