# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dragon 64 RS-232: MOS 6551 ACIA at $FF04-$FF07.

House confidence marks:
  [C] confirmed against the vendored Dragon 64 BASIC source + live
      real-ROM traces (docs/dragon32/s6-cartridge-notes.md)
  [S] supposition (6551 datasheet law, unverified against hardware)

Register map [C ECBO64.SA equates]: RSTXD/RSRXD $FF04 (data),
RSSTAT $FF05 (status), RSCMD $FF06 (command), RSCNT $FF07 (control).

ROM driver law [C, ECBO64.SA]:
  - ZOUTHS (TX): poll RSSTAT bit4 ($10, TX register empty), then
    write the byte to RSTXD.  No command-register setup needed.
  - ZINHST (RX): set command bit0 (DTR), poll RSSTAT bit3 ($08,
    RX register full), read RSRXD, clear DTR.
  - ZSTBAU: control-register low nibble selects baud
    (RSTAB FCB $3,$6,$7,$8,$A,$C,$E).
  - INTWDG (IRQ handler): reads RSSTAT, bit7 = interrupt from the
    6551 — the ROM POLLS the chip's interrupt state [C].

Timing law [S, revised after the S7 storm trace]: the 6551 has a
TX holding register + shift register.  TXRDY (status b4) means the
HOLDING register is empty: it goes 0 for a few cycles after a
write (holding -> shift transfer) and returns to 1 while the byte
is still shifting.  The ROM's ZOUTHS polls b4 and never waits a
byte-time [C].  The byte is captured at the transfer.  The ACIA's
own interrupt state is modelled for status b7 (the ROM's INTWDG
polls it [C]), but the IRQ pin is NOT wired to the 6809 on the
Dragon 64 [S: the 32K-mode IRQ handler ($9D3D, the D32 VSYNC law)
never reads RSSTAT — a wired IRQ pin with the $0A init command
would storm the real machine exactly as it storms ours].
"""

# control-register bits 0-3 -> baud rate [S: 6551 datasheet table]
BAUD_TABLE = {
    0x0: None,   # 0000: external clock [S unused]
    0x1: 50, 0x2: 75, 0x3: 110, 0x4: 134, 0x5: 150, 0x6: 300,
    0x7: 600, 0x8: 1200, 0x9: 1800, 0xA: 2400, 0xB: 3600,
    0xC: 4800, 0xD: 7200, 0xE: 9600, 0xF: 19200,
}

HOLD_CYCLES = 8  # holding -> shift register transfer delay [S]


class ACIA6551:
    """One-shot TX IRQ + level RX IRQ [S]; polled drivers see the
    same bits the real ROM polls [C]."""

    def __init__(self, capture=None, clock_hz=3579545 / 4):
        # cycle domain: machine cycles (the SAM-clock domain the
        # frame scheduler counts, 3.58 MHz; kept for the baud table)
        self.clock_hz = clock_hz
        self.control = 0x00     # RSCNT ($FF07)
        self.command = 0x00     # RSCMD ($FF06)
        self.rx_byte = None    # receiver data register
        self.rx_overrun = False
        self.parity_error = False
        self.framing_error = False
        self.tx_holding = None  # byte waiting to move to the shifter
        self.tx_transfer_at = 0  # cycle of the holding->shift move
        self.shift_until = 0     # shift register busy until (info only)
        self.tx_irq = False    # one-shot TX interrupt state (b7) [S]
        self.dcd = True         # no carrier [S]
        self.dsr = True         # no dataset [S]
        # transmitted bytes land here (list or callback)
        self.capture = capture if capture is not None else []

    # ------------------------------------------------------------- helpers
    def _emit(self, value):
        if callable(self.capture):
            self.capture(value)
        else:
            self.capture.append(value)

    def baud(self):
        return BAUD_TABLE.get(self.control & 0x0F)

    def dtr(self):
        return bool(self.command & 0x01)  # [C: ZINHST sets it]

    def rts(self):
        return bool(self.command & 0x02)  # [S: TX interrupt enable]

    def rx_full(self):
        return self.rx_byte is not None

    def tx_empty(self):
        """Holding-register-empty view of status b4 [S]: a written
        byte occupies it only until it moves to the shift register."""
        return self.tx_holding is None

    def shifting(self):
        """True while the shift register is still sending (host-side
        information; does not gate any status bit) [S]."""
        return self._now < self.shift_until

    def irq_active(self):
        """Chip interrupt state (status bit7) [S law, C use]:
        level while RX full + DTR; one-shot after a holding->shift
        transfer when RTS (transmitter interrupt) is enabled."""
        if self.rx_full() and self.dtr():
            return True
        return self.tx_irq

    # ------------------------------------------------------------ host API
    def host_send(self, value):
        """A serial device delivers a byte to the Dragon (RX path)."""
        if self.rx_byte is not None:
            self.rx_overrun = True  # [S: overrun latches until read]
        self.rx_byte = value & 0xFF
        self.parity_error = False
        self.framing_error = False

    # ------------------------------------------------------- register file
    def read_status(self):
        st = 0x00
        if self.parity_error:
            st |= 0x01
        if self.framing_error:
            st |= 0x02
        if self.rx_overrun:
            st |= 0x04
        if self.rx_full():
            st |= 0x08
        if self.tx_empty():
            st |= 0x10
        if self.dcd:
            st |= 0x20  # [S: 1 = no carrier]
        if self.dsr:
            st |= 0x40  # [S: 1 = no dataset]
        if self.irq_active():
            st |= 0x80
        # reading the status register retires the TX one-shot [S]
        self.tx_irq = False
        return st

    def read_data(self):
        value = self.rx_byte if self.rx_byte is not None else 0x00
        self.rx_byte = None
        self.rx_overrun = False
        self.parity_error = False
        self.framing_error = False
        return value

    def write_data(self, value):
        self.tx_holding = value & 0xFF
        self.tx_transfer_at = self._now + HOLD_CYCLES
        baud = self.baud()
        if baud:
            self.shift_until = self.tx_transfer_at + int(
                self.clock_hz * 10 / baud)
        else:
            self.shift_until = self.tx_transfer_at  # external clock [S]
        # writing the data register retires a pending TX interrupt [S]
        self.tx_irq = False

    def write_command(self, value):
        self.command = value & 0xFF

    def write_control(self, value):
        self.control = value & 0xFF

    # ----------------------------------------------------------- stepping
    _now = 0  # set by the machine each step

    def step(self, cycles):
        self._now = cycles
        if (self.tx_holding is not None
                and cycles >= self.tx_transfer_at):
            self._emit(self.tx_holding)
            self.tx_holding = None
            # TX interrupt state: one-shot, RTS-gated [S]
            if self.rts():
                self.tx_irq = True
