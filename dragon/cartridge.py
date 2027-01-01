# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S6: Dragon 32 cartridge support.

Cartridge law [C, real-ROM boot trace + ROM disassembly]:
- Cartridge space is $C000-$FEFF, only visible in SAM map type 1
  (in map type 0 the ROM mirror covers the whole upper 32K) [C].
- At boot (after switching to map type 1) the ROM executes at $B432:
      LDX #$444B ; CMPX $C000 ; LBEQ $C002
  i.e. a cartridge whose first two bytes are "DK" ($44 $4B)
  RECEIVES CONTROL at $C002 and the BASIC sign-on never happens.
  Without the signature the ROM continues into BASIC.  Exactly two
  bytes are probed ($C000/$C001, one LDD) [C].
- The CART line of the cartridge connector goes to PIA1 CB1 and
  generates an FIRQ when the ROM enables it [C port-tables.md;
  the design-spec's PIA0-CA1 claim is superseded by this].
- Writes into cartridge space are lost (RAM is $0000-$7FFF) [C].

Dragon 64 extension (RAM at $8000 bank law, ACIA): deferred [TBD],
see design-spec S7.
"""

CART_BASE = 0xC000
CART_END = 0xFF00          # exclusive: $C000-$FEFF
SIGNATURE = b"DK"          # $44 $4B [C]


class Cartridge:
    """A mounted cartridge ROM image."""

    def __init__(self, rom, base=CART_BASE):
        rom = bytes(rom)
        if not rom:
            raise ValueError("cartridge ROM is empty")
        if base != CART_BASE:
            raise ValueError("Dragon 32 cartridge base must be $%04X"
                             % CART_BASE)
        if len(rom) > CART_END - CART_BASE:
            raise ValueError("cartridge ROM too large: %d bytes "
                             "(max %d)" % (len(rom), CART_END - CART_BASE))
        self.rom = rom
        self.base = base

    @property
    def size(self):
        return len(self.rom)

    @property
    def autostart(self):
        """True if the ROM boot check will jump into the cart [C]."""
        return self.rom[:2] == SIGNATURE

    def read(self, addr):
        off = addr - self.base
        if 0 <= off < len(self.rom):
            return self.rom[off]
        return 0x00  # unpopulated cart space [S: open-bus law TBD]
