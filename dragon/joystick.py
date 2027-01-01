# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5: Dragon 32 joystick / paddle pots via the DAC-comparator loop.

Mechanism [C, real-ROM JOYSTK traces, docs/dragon32/s5-peripherals-notes.md]:
The ROM's JOYSTK routine (SAR loop $BD5F-$BD7F, mux setup $BD41)
writes a threshold to the PIA1 A DAC ($FF20, 6-bit) and reads
PIA0 PA7, the comparator output.  It does a 6-step successive
approximation (B starts $80, mask $40 halving), repeats until two
passes agree, sweeps ALL FOUR mux channels on the first JOYSTK in
a statement, and caches the four results (later JOYSTKs in the
same statement re-read the cache).

Mux law [C]: the analogue mux select = PIA0 ctrl bit 3 of each
side (values observed: $FF01/$FF03 written 0x3C/0x34 and 0x3D/0x35;
the four states differ in bit 3 of each ctrl byte):
  JOYSTK(0) right X  -> (a_ctrl bit3, b_ctrl bit3) = (0, 0)
  JOYSTK(1) right Y  -> (1, 0)
  JOYSTK(2) left  X  -> (0, 1)
  JOYSTK(3) left  Y  -> (1, 1)

Comparator law [C, verified: PRINT JOYSTK(0..3) returns the pot
values exactly]: PA7 = 1 while DAC value <= pot value, else 0.
No stick attached -> pot 63 -> JOYSTK reads 63.

Fire buttons ground PA0 (right) / PA1 (left) [C port-tables];
they share keyboard rows 0/1, so they are modelled as held keys
(keyboard.down(0, 0) / keyboard.down(0, 1) approximates a fire
press in every column [S]).
"""

RIGHT_X, RIGHT_Y, LEFT_X, LEFT_Y = 0, 1, 2, 3


class Joystick:
    """Four 6-bit pots, 0-63 (63 = centred / no stick)."""

    def __init__(self, right_x=63, right_y=63, left_x=63, left_y=63):
        self.pots = [right_x, right_y, left_x, left_y]
        self.machine = None
        self._orig_read = None

    def set_pot(self, index, value):
        self.pots[index] = max(0, min(63, int(value)))

    def attach(self, machine):
        self.machine = machine
        self._orig_read = machine.pia0.on_a_read

        def on_a_read():
            kb = self._orig_read() if self._orig_read else 0xFF
            return (kb & 0x7F) | (self.comparator() << 7)

        machine.pia0.on_a_read = on_a_read

    def detach(self):
        self.machine.pia0.on_a_read = self._orig_read
        self.machine = None

    # --------------------------------------------------------- mux law
    def _mux(self):
        a = self.machine.pia0.a_ctrl & 0x3F
        b = self.machine.pia0.b_ctrl & 0x3F
        return ((a >> 3) & 1, (b >> 3) & 1)

    def _selected_pot(self):
        # traced map [C]: JOYSTK 0,1,2,3 -> (0,0),(1,0),(0,1),(1,1)
        ca, cb = self._mux()
        if (ca, cb) == (0, 0):
            return self.pots[RIGHT_X]
        if (ca, cb) == (1, 0):
            return self.pots[RIGHT_Y]
        if (ca, cb) == (0, 1):
            return self.pots[LEFT_X]
        return self.pots[LEFT_Y]

    # -------------------------------------------------- comparator law
    def comparator(self):
        dac = (self.machine.pia1.a_data >> 2) & 0x3F
        return 1 if dac <= self._selected_pot() else 0
