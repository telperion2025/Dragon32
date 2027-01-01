# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dragon 32 keyboard matrix law [C].

Oracle: DragonPy keyboard_map.py (matches the Dragon32Keyboard4.JPG
schematic on The Dragon Archive), cross-checked against port-tables.md.

PIA0 A side ($FF00) = rows PA0-PA6, active LOW (pressed key clears the
row bit; idle read = 0xFF).  PIA0 B side ($FF02) = column select, a
column is SELECTED when its PB bit is 0 (active low).  PA7 = joystick
comparator (reads high when idle).

      PB0 PB1 PB2 PB3 PB4 PB5 PB6 PB7
PA0 |  0   1   2   3   4   5   6   7
PA1 |  8   9   :   ;   ,   -   .   /
PA2 |  @   A   B   C   D   E   F   G
PA3 |  H   I   J   K   L   M   N   O
PA4 |  P   Q   R   S   T   U   V   W
PA5 |  X   Y   Z  UP  DN  LFT RGT SPC
PA6 | ENT CLR BRK  -   -   -   -  SHF
"""

# (column, row) per key, unshifted meanings [C]
KEY_MATRIX = {
    "0": (0, 0), "1": (1, 0), "2": (2, 0), "3": (3, 0),
    "4": (4, 0), "5": (5, 0), "6": (6, 0), "7": (7, 0),
    "8": (0, 1), "9": (1, 1), ":": (2, 1), ";": (3, 1),
    ",": (4, 1), "-": (5, 1), ".": (6, 1), "/": (7, 1),
    "@": (0, 2), "A": (1, 2), "B": (2, 2), "C": (3, 2),
    "D": (4, 2), "E": (5, 2), "F": (6, 2), "G": (7, 2),
    "H": (0, 3), "I": (1, 3), "J": (2, 3), "K": (3, 3),
    "L": (4, 3), "M": (5, 3), "N": (6, 3), "O": (7, 3),
    "P": (0, 4), "Q": (1, 4), "R": (2, 4), "S": (3, 4),
    "T": (4, 4), "U": (5, 4), "V": (6, 4), "W": (7, 4),
    "X": (0, 5), "Y": (1, 5), "Z": (2, 5),
    "UP": (3, 5), "DOWN": (4, 5), "LEFT": (5, 5), "RIGHT": (6, 5),
    " ": (7, 5),
    "ENTER": (0, 6), "CLEAR": (1, 6), "BREAK": (2, 6),
    "SHIFT": (7, 6),
}

# Characters the ROM echo/types for matrix positions: unshifted Dragon
# types uppercase letters and its own punctuation directly [C].
MATRIX_CHAR = {v: k for k, v in KEY_MATRIX.items()}


class Keyboard:
    """Held-key set of matrix (col, row) positions."""

    def __init__(self):
        self.held = set()

    def down(self, col, row):
        self.held.add((col, row))

    def up(self, col, row):
        self.held.discard((col, row))

    def rows_for_columns(self, pb):
        """PA byte for the given PIA0 B output latch: start idle (0xFF),
        clear every row bit with a held key in an ACTIVE (0) column [C].
        PA7 = joystick comparator, idle high."""
        result = 0xFF
        for (col, row) in self.held:
            if not (pb >> col) & 1:
                result &= ~(1 << row) & 0xFF
        return result | 0x80
