# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dragon 32 screen text decode [C].

VDG alpha mode via SAM display offset F (7 bits at $FFC6-$FFD3, even
addr clears / odd sets, base = F * $0200).  Screen = 32x16 chars, one
byte per cell, 512 bytes total (default $0400).

Character law [C, oracle DragonPy dragon_charmap.py]:
  $00-$1F -> ASCII + $40   (letters etc.)
  $20-$3F -> ASCII         (digits, punctuation)
  bit 6 (INV) / bit 7 (!A/S semigraphics) ignored for text assertions.
"""


def char_from_byte(value):
    v = value & 0xFF
    low = v & 0x3F
    if low <= 0x1F:
        return chr(low + 0x40)
    return chr(low)


def screen_text(ram, base=0x0400):
    """Decode 32x16 screen text lines from RAM at the given base."""
    lines = []
    for row in range(16):
        chars = []
        for col in range(32):
            addr = base + row * 32 + col
            if 0 <= addr < len(ram):
                chars.append(char_from_byte(ram[addr]))
            else:
                chars.append(" ")
        lines.append("".join(chars).rstrip())
    return lines


def screen_string(ram, base=0x0400):
    return "\n".join(screen_text(ram, base))
