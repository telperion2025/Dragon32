# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5: Centronics printer capture.

Dragon printer law [C, real-ROM PRINT#-2 traces]:
- Character data is written to PIA0 PB ($FF02) (shared with the
  keyboard column latch; the printer data lines hang off the same
  74LS244 driver [C port-tables]).
- The strobe is PIA1 PA1 ($FF20 bit 1): the ROM writes 2 (strobe)
  then 0 (release) around every character, so a PB data write that
  is immediately followed by a $FF20 write with bit 1 set is a
  printer byte, not keyboard column scanning.
- PIA1 PB0 is !BUSY [C port-tables]; our PIA1 B latch idles 0 =
  not busy, which is what the ROM expects (no stall observed).
- Dragon BASIC has no LPRINT (?SN ERROR [C]); output goes through
  PRINT#-2,<expr> and LLIST.

PrinterCapture collects the bytes into `.data` (bytearray) and
`.text` (latin-1 string, CR/LF kept), optionally flushing to a
file on detach.
"""

STROBE_MASK = 0x02  # PIA1 PA1


class PrinterCapture:
    """Capture Centronics output bytes."""

    def __init__(self, path=None):
        self.data = bytearray()
        self.path = path
        self.machine = None
        self._orig_pb_write = None
        self._orig_p1a_write = None
        self._last_pb = None  # (cycle, value)

    @property
    def text(self):
        return self.data.decode("latin-1")

    def attach(self, machine):
        self.machine = machine
        self._orig_pb_write = machine.pia0.on_b_write
        self._orig_p1a_write = machine.pia1.on_b_a_write

        def on_pb_write(v):
            self._last_pb = (machine.cpu.cycles, v)
            if self._orig_pb_write:
                self._orig_pb_write(v)

        def on_p1a_write(v):
            if v & STROBE_MASK and self._last_pb is not None:
                cycle, byte = self._last_pb
                # strobe follows the data write closely [C]
                if machine.cpu.cycles - cycle < 200:
                    self.data.append(byte)
                self._last_pb = None
            if self._orig_p1a_write:
                self._orig_p1a_write(v)

        machine.pia0.on_b_write = on_pb_write
        machine.pia1.on_b_a_write = on_p1a_write

    def detach(self):
        if self.path:
            with open(self.path, "wb") as f:
                f.write(bytes(self.data))
        self.machine.pia0.on_b_write = self._orig_pb_write
        self.machine.pia1.on_b_a_write = self._orig_p1a_write
        self.machine = None
