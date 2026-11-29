# The m6809 port (2026-11-29)

The Dragon 32's CPU core is the from-scratch MC6809 written for the
SuperPET Rung E (Commodore_PET repo, `pet6809/core.py`), ported verbatim
to `m6809/core.py` with its 85-test unit suite in `m6809/tests/`.
It is bus-agnostic (clean `read`/`write` interface), so the Dragon
machine layer (`dragon/machine.py`) plugs straight in.

The vendored DragonPy MC6809 package is demoted to behavioural oracle:
no code path in `m6809/` or `dragon/` imports it.

## Machine-layer laws settled by the boot session [C]

- **Reset vector:** $FFFE/$FFFF reads the ROM mirror (map type 0) ->
  $B3B4.  IRQ $FFF8 = $010C, FIRQ $BFFA = $0106, NMI $BFFC = $0109:
  these point into RAM stubs the ROM copies in at boot.
- **Map type 0:** ROM mirrored across the whole upper 32K except PIA/SAM
  holes.  Map type 1: $8000-$BFFF ROM, $C000-$FEFF unmapped (reads 0x00,
  the no-DOS probe), vector region keeps the ROM mirror.
- **Cold start:** the RAM test at $B3CA sweeps with COM until the first
  ROM byte reads back un-complemented (around $8000), then continues.
- **VSYNC:** one !FS edge per 59736-cycle frame feeds PIA0 CB1; the ROM
  enables its IRQ with $FF03 = $35; the handler ($9D3D, via RAM stub
  $010C) clears the flag by reading $FF02 (LDA $FF02 at $9D42).
  A PIA read that clears the C1 flag MUST also drop the CPU IRQ line,
  or the machine IRQ-storms and freezes (bug found and fixed 2026-11-29).
- **Screen:** text decode $00-$1F -> ASCII+$40, $20-$3F -> ASCII;
  screen base = SAM F x $0200 (default $0400).
- **Keyboard:** PIA0 B latch = active-low column select, rows read
  active-low at $FF00 (idle 0xFF); PA7 reads high (joystick comparator).

## Acceptance state

1. Boot to "(C) 1982 DRAGON DATA LTD / 16K BASIC INTERPRETER 1.0 /
   (C) 1982 BY MICROSOFT / OK" - ACHIEVED (dragon/tests/test_boot.py).
2. PRINT 9 -> " 9" through the real matrix - ACHIEVED.
3. Lockstep vs the DragonPy oracle: 255,198 instructions identical from
   reset before the first (benign) divergence, which is the IRQ delivery
   point (the oracle delivers its first VSYNC IRQ at a different op).
