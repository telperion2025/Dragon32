"""Dragon 32 cassette layer (S4): DAC capture, bit law, block container.

All laws extracted empirically from the real ROM's own tape routines
(byte writer $BE12, leader $BE68; see docs/dragon32/s4-cassette-notes.md)
and verified byte-exact against RAM at save time [C].

Tape-write law [C]:
  The ROM writes a stepped sine to the 6-bit DAC on PIA1 A ($FF20).
  Each bit = ONE sine cycle from the 36-entry table at $BE44-$BE67,
  written every ~19T (0-path) / ~23T (1-path):
    bit 0: 36 single-step walks of the table
    bit 1: 18 double-step walks (,Y++ sample skip = phase jump)
  Bits are emitted LSB-FIRST (the mask walks 1,2,4...$80).

Block container law [C]:
  128/129-byte leader of $55, sync $3C, then LSB-first bytes:
    type, length, payload..., checksum
  checksum = wrapping 8-bit sum of type + length + payload.
  filename block type $00 (15-byte header at buffer $01DA, name
  space-padded); data block type $01; after the last data block:
  a 2-byte $55 mini-leader + $3C + EOF block type $FF, len $00,
  checksum $FF.  Each block gets its own leader + sync.
"""

# PIA1 A ($FF20) write-event capture -------------------------------


class TapeOut:
    """Sinks (cycle, value) writes to the cassette DAC (PIA1 A)."""

    def __init__(self):
        self.events = []          # (cpu_cycle, dac_value)

    def attach(self, machine):
        machine.pia1.on_b_a_write = lambda v: self.events.append(
            (machine.cpu.cycles, v))

    def detach(self):
        pass


# bit law -----------------------------------------------------------

TABLE_START = 0x80  # first table sample ($BE44) marks a cycle start


def decode_bits(events):
    """(cycle, value) DAC writes -> list of bits (0/1).

    Splits the stream into sine cycles at each write of the table's
    first sample ($80).  A 36-write cycle = bit 0, an 18-write cycle
    (double-step walk) = bit 1.  The CSAVE pre-sample ($85 repeat) and
    motor-on/setup writes attach to the preceding chunk and are
    discarded by the length classification [C].
    """
    cycles = []
    cur = []
    for _t, v in events:
        if v == TABLE_START and cur:
            cycles.append(cur)
            cur = [(v,)]
        else:
            cur.append((v,))
    if cur:
        cycles.append(cur)
    bits = []
    for c in cycles:
        if len(c) == 18:
            bits.append(1)
        elif len(c) in (35, 36):
            # 36 = full single-step walk; 35 = the truncated final walk
            # at save end (still a 0-bit) [C]
            bits.append(0)
        # else: setup artefacts (motor-on $00 writes) - not a bit
    return bits


def bits_to_bytes(bits):
    """LSB-first bit stream -> bytes."""
    out = bytearray()
    for i in range(len(bits) // 8):
        b = 0
        for j in range(8):
            b |= bits[i * 8 + j] << j
        out.append(b)
    return out


# block container ----------------------------------------------------

LEADER_MIN = 100       # >=100 $55 bytes qualifies as a leader
SYNC = 0x3C


def parse_blocks(data):
    """Byte stream -> list of (type, payload) blocks; raises on bad sync
    or checksum.  Leaders ($55 runs) and $3C syncs are consumed."""
    blocks = []
    i = 0
    n = len(data)
    while i < n:
        # leader run
        run = 0
        while i < n and data[i] == 0x55:
            run += 1
            i += 1
        if i >= n:
            break
        if run < 2 or data[i] != SYNC:
            raise ValueError("expected leader+sync at byte %d "
                             "(run=%d, byte=%02X)" % (i, run, data[i]))
        i += 1  # sync
        if i + 2 > n:
            raise ValueError("truncated block header at byte %d" % i)
        typ = data[i]
        ln = data[i + 1]
        if i + 2 + ln + 1 > n:
            raise ValueError("truncated block payload at byte %d" % i)
        payload = bytes(data[i + 2:i + 2 + ln])
        csum = data[i + 2 + ln]
        calc = (typ + ln + sum(payload)) & 0xFF
        if csum != calc:
            raise ValueError("checksum mismatch at byte %d: "
                             "read %02X calc %02X" % (i, csum, calc))
        blocks.append((typ, payload))
        i += 2 + ln + 1
    return blocks


def decode_tape(events):
    """Full pipeline: DAC events -> verified blocks."""
    return parse_blocks(bits_to_bytes(decode_bits(events)))


# encode: blocks -> DAC-level timeline (for playback / .wav) --------

def _byte_bits(value):
    return [(value >> j) & 1 for j in range(8)]  # LSB first


def bits_to_level_events(bits, t0=0, t_short=18 * 23, t_long=36 * 19):
    """Bits -> (duration_T, level) timeline, one sine cycle per bit:
    bit 0 = t_long, bit 1 = t_short, alternating polarity [S].
    (Playback timing approximated to the ROM's own cadence; the CLOAD
    reader only measures half-cycle durations.)"""
    events = []
    level = 0
    t = t0
    for bit in bits:
        dur = t_long if bit == 0 else t_short
        events.append((dur, level))
        level ^= 1
        t += dur
    return events


def blocks_to_bits(blocks):
    """Blocks -> bit stream: leader+sync per block, EOF mini-leader."""
    bits = []
    leader = _byte_bits(0x55) * 128 + _byte_bits(0x55) + _byte_bits(SYNC)
    for k, (typ, payload) in enumerate(blocks):
        bits.extend(leader)
        ln = len(payload)
        body = [typ, ln] + list(payload) + [(typ + ln + sum(payload)) & 0xFF]
        for b in body:
            bits.extend(_byte_bits(b))
    return bits


# playback: cassette IN ---------------------------------------------
#
# Read law [C, from the ROM]: the reader ($BDA5 via $BD91/$BD8A) polls
# $FF20 and rotates bit 0 (cassette input level) into carry, counting
# loop passes (pulse width) into $82; a bit is 1 if the half-cycle is
# narrow (CMPB $92 carry law).  Bytes assemble LSB-first (RORA at
# $BDB3).  The motor is CA2 (bit 3 of $FF21, $BDCF ORA #$08).

import bisect


class TapeIn:
    """Plays a captured DAC event stream back into the cassette input.

    level(t) = 1 if the last DAC write at or before t had value >= 128.
    The stream is anchored at the moment the ROM turns the tape motor
    on (CA2 set in PIA1 A control); a constant phase offset is harmless
    because the reader measures half-cycle durations, not position.
    """

    THRESHOLD = 0x80

    def __init__(self, events):
        # drop everything before the largest inter-event gap (setup
        # noise, e.g. a stray boot-time write long before the save)
        if len(events) > 1:
            gaps = [events[i + 1][0] - events[i][0]
                    for i in range(len(events) - 1)]
            cut = gaps.index(max(gaps)) + 1
            events = events[cut:]
        self.times = [t for t, _v in events]
        self.levels = [1 if v >= self.THRESHOLD else 0 for _t, v in events]
        self.origin = None          # cycle of motor-on
        self.machine = None
        self._orig_write_ctrl = None

    def attach(self, machine):
        self.machine = machine
        machine.pia1.on_a_read = lambda: self.level(machine.cpu.cycles)
        self._orig_write_ctrl = machine.pia1.write_ctrl

        def write_ctrl(side, value):
            if side == "a" and (value & 0x08) and self.origin is None:
                # CA2 bit set in the A control register: motor on
                self.origin = machine.cpu.cycles
            return self._orig_write_ctrl(side, value)

        machine.pia1.write_ctrl = write_ctrl

    def detach(self):
        self.machine.pia1.on_a_read = None
        self.machine.pia1.write_ctrl = self._orig_write_ctrl

    def level(self, cycle):
        if self.origin is None or not self.times:
            return 0
        t = cycle - self.origin
        i = bisect.bisect_right(self.times, t) - 1
        if i < 0:
            # before the first sample: the tape's initial level
            return self.levels[0] if self.times[0] >= 0 else 0
        return self.levels[i]
