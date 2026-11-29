# S6 — Cartridge notes

Stage goal (design spec): CART line, .rom mount, optional D64
(RAM at $8000 bank law, ACIA).  Status: **cartridges complete**
(dragon/cartridge.py, machine mount/CART API, snapshot support;
tests in dragon/tests/test_cart.py).  **D64 extension deferred**
[TBD, S7+: banking law unverified without a D64 ROM image].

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

- D64 extension: RAM at $8000 bank law, ACIA — deferred [TBD].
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
