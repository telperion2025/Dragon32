# S6 — Cartridge notes

Stage goal (design spec): CART line, .rom mount, optional D64
(RAM at $8000 bank law, ACIA).  Status: **complete, including the
Dragon 64 extension** (dragon/cartridge.py, machine mount/CART API,
snapshot support, D64 dual-ROM + 64K BASIC; tests in
dragon/tests/test_cart.py and dragon/tests/test_d64.py).

Confidence marks: [C] confirmed against real-ROM execution traces,
[S] supposition, [TBD] open.

## Autostart law [C]

- The boot ROM executes the cartridge check at $B432 [C, disassembly
  driven by the trace-driven tool]:

      LDX #$444B        ; "DK"
      CMPX $C000
      LBEQ $C002

  i.e. it reads exactly two bytes ($C000/$C001, one LDD at $B438,
  traced at cycle ~958k) and if the cartridge starts with "DK"
  ($44 $4B) control transfers to **$C002** — the BASIC sign-on
  never happens.  Without the signature the ROM boots BASIC.
- The probe happens with the SAM still in **map type 0** [C]: the
  only TY write during the whole boot is $FFDE (clear) at cycle
  ~239 from $BB72; the machine runs in map type 0 forever.
- Therefore a mounted cartridge must override the ROM mirror by
  address decode: the bus law is "a mounted cart wins in
  $C000-$FFDF in BOTH map types" [C, the only reading consistent
  with the probe trace]; $FFE0-$FFFF keeps the ROM mirror so the
  reset/IRQ vectors stay valid.  (Earlier map-1-only thinking was
  wrong — the probe never runs in map type 1.)
- Cart space: $C000-$FEFF (port-tables [C]); writes into it are
  lost (RAM is $0000-$7FFF).  Unpopulated space reads 0x00 [S,
  open-bus law TBD].

## CART line [C]

- The cartridge connector's CART line goes to **PIA1 CB1** and
  drives the 6809 **FIRQ** [C port-tables.md; this supersedes the
  design-spec section-2 claim of "PIA0 CA1", which is !HS].
- Machine wiring change (S6): PIA0 IRQ outputs feed the CPU IRQ
  line, PIA1 outputs feed FIRQ.  Full regression suites (42
  dragon + 90 m6809) stay green, so the boot never depends on
  PIA1-on-IRQ [C].
- After boot the ROM leaves PIA1 B ctrl at $0x37: CB1 is
  **rising-edge** with IRQ enabled [C].  So `cart_assert()`
  (line pulled low) does not latch the flag; `cart_release()`
  (rising edge) does.
- The FIRQ vector points at $BFFA → $0106, and the ROM leaves
  **three zero bytes** there ($0106-$0108) — no FIRQ handler is
  installed [C].  An unmasked CART FIRQ therefore derails the
  machine exactly like real hardware (NEG $00 filler runs into
  the $010C IRQ stub's `JMP $9D3D` without an interrupt frame).
  A cart that wants the interrupt must install its own handler
  first.  The stub layout after boot:
  $0106: 00 00 00 (FIRQ), $0109: 7E B4 69 (NMI → JMP $B469),
  $010C: 7E 9D 3D (IRQ → JMP $9D3D, the VSYNC handler).

## API

- `dragon.cartridge.Cartridge(rom)`: validates size (max
  $3F00 bytes), `.autostart` property (DK law), `.read(addr)`.
- `machine.mount_cart(cart)` / `unmount_cart()`,
  `cart_assert()` / `cart_release()` (PIA1 CB1 edges).
- Snapshots (dragon/snapshot.py) now carry the mounted cartridge
  (ROM bytes + base) in the state dict (`cartridge: null` when
  unmounted); version stays 1 (the key is optional).

## Demo

`tools/mount_rom.py [cart.rom]` — boots with a real image, or with
a built-in synthetic DK cart (hand-assembled 6809 that fills the
text buffer with letters via PIA1 and spins), verifying the
autostart handoff end-to-end [C].

## Open items

- ~~D64 extension: RAM at $8000 bank law, ACIA — deferred [TBD]~~
  Done: see "Dragon 64 implementation" below.
- Open-bus read value for unpopulated cart space [TBD S7].
- A real commercial cart image would be a better acceptance
  candidate than the synthetic one (resource: The Dragon Archive
  cart dumps, unreachable from sandbox — retry from Zeus).

## Dragon 64 ROMs (S6 resource, 2026-11-29)

Both D64 ROM halves are committed (same provenance chain as
d32.rom: Steve Evans dumps → The Dragon Archive → Abdess/retrobios
GitHub, bios/Dragon/Dragon/):

- `roms/d64_1.rom.b64` — 16384 bytes, md5 5f0bee59710e55f5880e74890912ed78.
  The 32K-mode BASIC (d64bas): differs from d32.rom in only 508 of
  16384 bytes [C], boots in this emulator unchanged (sign-on
  identical to the D32, ends in OK).
- `roms/d64_2.rom.b64` — 16384 bytes, md5 fd91edce7be5e7c2d88e46b76956a8aa.
  The 64K BASIC ("(C) 1983 DRAGON DATA LTD" sign-on).  Not a
  cold-boot image: it is selected at $8000 via PIA1 PB2 and entered
  at its own vector [C string evidence; exact entry law TBD S7].
  Mounted naively at $8000 the machine fills the screen with '@'
  and derails [C observed].

## Dragon 64 banking and entry law [C from the recovered source]

The Microsoft/Eurohard source listing (resources/dragon64-basic-src/,
upstream github.com/davidlinsley/DragonBasic) settles the D64
extension completely.  Key files: ECBOEM.SA (hardware init + the
"DRAGON 64 BASIC DOWNLOADER"), ECBM64.SA (64K-mode BASIC init),
ECBO64.SA (I/O equates incl. the 6551 ACIA).

- **PB2 ROM-select law [C]:** PIA1 PB2 selects which 16K ROM sits at
  $8000-$BFFF: PB2 low = ROM 2 (64K BASIC), PB2 high = ROM 1.  By
  default PB2 is an INPUT ($FF22 DDR PB = $F8: PB0-PB2 inputs [C
  HDRINI]), so switching ROMs means the DDR/ctrl bit-2 dance seen
  in the downloader (read P1CRB, select DDR via ctrl bit 2, ORB #4,
  restore ctrl, drive PB2).
- **64K-mode entry law [C]:** ROM 1's BOOT64 copies a small loader
  into the cassette buffer ($1DA); the loader checks FLAG64 ($11A)
  = $55 and a 16-bit running checksum CSUM64 ($11B), then copies
  ROM 2 from $8000 to RAM $C000-$FEFF **alternating SAM map types
  per 16-bit word: map 0 to read the ROM, map 1 to write RAM** —
  this is the "RAM at $C000" bank law.  The ROM 2 image carries a
  "64" flag at $BFF0 ($36 $34) and the interrupt vector block at
  $BFF2 (SWI3/SWI2/FIRQ/IRQ/SWI/NMI/POWRUP).  Cold start entry =
  RAM $C000, warm start = $C003.  The D64 init also sets SAM F1
  ($FFC9) and the 64K RAM option M1 ($FFDD) [C].
- **ACIA law [C]:** the D64's RS-232 is a 6551 ACIA at $FF04-$FF07
  (RSTXD/RSRXD $FF04, RSSTAT $FF05, RSCMD $FF06, RSCNT $FF07),
  initialised with LDD #$0A98 → RSCMD (via the $FF06 command and
  $FF07 control registers).
- **PIA init law [C, HDRINI]:** PIA0 DDRA = input ($00), DDRB =
  output ($FF); PIA1 DDRA = $FE (PA0 cassette in, PA1-7 out: DAC +
  printer strobe), DDRB = $F8 (PB0 !BUSY, PB1, PB2 ROM select
  inputs); ctrl regs $34 (interrupts off, negative edge, CA2/CB2
  follow CR bit 3).
- In 64K BASIC, interrupts (incl. FIRQ) are unmasked just before
  the sign-on, with the comment "Allow the cartridge to interrupt
  now" [C ECBM64.SA] — unlike D32 BASIC, whose FIRQ stub stays
  three zero bytes.

These laws supersede the [TBD] markers for the D64 extension; the
emulation work itself is scheduled with S7.

## Dragon 64 implementation (S6, 2026-11-29)

Implemented in `DragonMachine(rom, ram_size=0x10000, rom2=...)`
(dragon/machine.py) and accepted by real-ROM execution
(dragon/tests/test_d64.py: 32K-mode boot, `EXEC` → 64K BASIC
sign-on "(C) 1983 BY MICROSOFT", RAM at $C000 byte-identical to
ROM 2).  All laws below [C from live traces of the real D64 ROMs]:

- **ROM select:** `selected_rom()` returns ROM 2 iff PIA1 PB2 is
  driven low (DDRB bit 2 output AND PB bit 2 clear); otherwise PB2
  is an input pulled high and ROM 1 serves every $8000+ mirror
  read in BOTH map types.  Guard: the CPU reset reads the bus
  before the PIAs exist, so `selected_rom()` must tolerate a
  missing `pia1` (the S6 cartridge lesson, again).
- **`EXEC` acceptance law:** typing `EXEC` (no argument) in the
  32K-mode BASIC runs ROM 1's BOOT64 → loader (in this retrobios
  build the loader sits at RAM $0235, not the source's $1DA
  CASBUF [C trace]), which does the PB2 dance, checks the "64"
  flag at $BFF0, copies ROM 2 $8000-$FEFF into RAM $C000-$FEFF
  via per-word map 0/1 alternation, and cold-enters RAM $C000.
- **64K option law (the one that mattered):** with SAM R1 set
  ($FFDD, "M1" — ram_size reg bit 1 in our SAM class, value 2 at
  entry [C trace]) and 64K physical RAM, **map type 1 serves RAM
  at $8000-$FFDF for reads AND writes**, not the 32K-mode ROM
  window.  Proof: the 64K BASIC parks its 6809 hardware stack at
  $BF28 (STKTOP = $BFF0 - STRSPC) inside the $8000-$BFFF window;
  under the 32K alias law a JSR push there is destroyed and the
  first RTS derails to $0000.  The 32K alias law (map-1 write at
  $8000-$BFFF copies the selected ROM byte into RAM) only holds
  when the 64K option is OFF.
- **Map-1 $C000-$FFDF:** RAM read+write when `addr < len(ram)`
  (the copy loop's write side); $FFE0-$FFFF keep the selected
  ROM's vector mirror in both map types.
- **ACIA (full model, S7):** registers $FF04-$FF07 exist only
  when `rom2` is present, backed by dragon/acia.py (6551
  double-buffered TX law, RX host_send + DTR handshake, b7
  interrupt state — **polled by the ROM's INTWDG, the IRQ pin is
  NOT wired to the 6809** [S storm law, see s7-conformance-notes]).
  ROM acceptance: PRNFLG + PRINT#-2 through ZOUTHS.  The 32K-mode
  HDRINI writes LDD #$0A98 to RSCMD/RSCNT during boot [C]; full
  serial laws in docs/dragon32/s7-conformance-notes.md.
- **Snapshot:** `rom2_sha256` is an optional key; loading a
  snapshot that carries it into a machine without ROM 2 raises
  (version stays 1; the key is additive).

Probe lessons this session: the DDR dance through $FF22/$FF23 is
ctrl-bit-2 select (0x00 = DDR next, 0x04 = data next) — the
white-box test initially had it backwards; and the crash trail
"PC executes bytes that look like a token table" was a red
herring — the mis-mirrored offset made ROM data look like the
executed stream; always recompute mirror offsets before reading
ROM files against live traces.
