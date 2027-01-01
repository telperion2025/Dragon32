# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5/S7: 6-bit DAC sound capture + PB1 1-bit mix and WAV synthesis.

Laws [C, real-ROM probes, docs/dragon32/s5-peripherals-notes.md]:
- The DAC is PIA1 A data bits PA2-PA7 ($FF20 write), 6-bit
  (value >> 2).  SOUND tone,duration writes a repeating 4-step
  pattern {126, 252, 126, 0} (~1296 cycles between writes for
  SOUND 1,1) via the ROM's audio routine.

S7 mix laws [C]:
- PIA1 CB2 gates the DAC path into the audio output [C
  6809.org.uk hardware page: "CB2 enables the analogue audio
  output from side Y of the analogue multiplexer"].  The ROM's
  own SOUND routine drives PIA1 B ctrl $3F (CRB b3=1 set/reset
  mode, b4=1 -> CB2 high) for the tone's duration and restores
  $37 after [C trace: exactly two B-ctrl writes around the DAC
  pattern].  Boot leaves b_ctrl=$37 -> DAC muted.
- PIA1 PB1 is a 1-bit sound source INDEPENDENT of the analogue
  mux [C 6809.org.uk]: it sums onto the sound node regardless of
  CB2.  Its contribution level is [S]: a full-scale step (a 1-bit
  DAC: low = 0, high = 63, clamped after summing with the DAC).

SoundOut records (cycle, value) events on the PIA1 A DAC, the B
data latch (PB1 bit) and the B ctrl register, chained after any
existing listeners (e.g. cassette TapeOut), and synthesizes a WAV
with the stdlib `wave` module: hold-last-value steps, mixed as
level = min(63, (dac if CB2 high else 0) + 63*PB1), then
AC-coupled by subtracting the running midpoint [S].
"""

import wave
from array import array

CPU_HZ = 894886  # NTSC 2/3 rate [C]


class SoundOut:
    """Sink for PIA1 A DAC writes, PB latch writes and B ctrl writes."""

    def __init__(self):
        self.times = array("q")     # cpu cycle per DAC write
        self.values = bytearray()   # 6-bit DAC value (PA2-PA7)
        self.pb_times = array("q")  # PB write cycles (PB1 1-bit source)
        self.pb_values = bytearray()
        self.ctrl_times = array("q")  # PIA1 B ctrl writes (CB2 gate)
        self.ctrl_values = bytearray()
        self.machine = None
        self._orig_a_write = None
        self._orig_b_write = None
        self._orig_b_ctrl = None
        # latch state at attach time (initial levels) [C]
        self.t0_dac = 0
        self.t0_pb1 = 0
        self.t0_cb2 = 0

    @property
    def events(self):
        return zip(self.times, self.values)

    # ------------------------------------------------------------- CB2 law
    @staticmethod
    def cb2_high(ctrl):
        """CB2 output level from PIA1 B ctrl [C/C]: high only in
        set/reset mode (b3=1) with b4 set — the ROM's SOUND law."""
        return 1 if (ctrl & 0x18) == 0x18 else 0

    def attach(self, machine):
        self.machine = machine
        self._orig_a_write = machine.pia1.on_b_a_write
        self._orig_b_write = machine.pia1.on_b_write
        self._orig_b_ctrl = machine.pia1.write_ctrl
        # initial levels at attach [C]
        self.t0_dac = (machine.pia1.a_data >> 2) & 0x3F
        self.t0_pb1 = 1 if machine.pia1.b_data & 0x02 else 0
        self.t0_cb2 = self.cb2_high(machine.pia1.b_ctrl)

        def on_a_write(v):
            self.times.append(machine.cpu.cycles)
            self.values.append((v >> 2) & 0x3F)
            if self._orig_a_write:
                self._orig_a_write(v)

        def on_b_write(v):
            self.pb_times.append(machine.cpu.cycles)
            self.pb_values.append(v)
            if self._orig_b_write:
                self._orig_b_write(v)

        def on_b_ctrl(side, value):
            self._orig_b_ctrl(side, value)
            if side == "b":
                self.ctrl_times.append(machine.cpu.cycles)
                self.ctrl_values.append(machine.pia1.b_ctrl)

        machine.pia1.on_b_a_write = on_a_write
        machine.pia1.on_b_write = on_b_write
        machine.pia1.write_ctrl = on_b_ctrl

    def detach(self):
        self.machine.pia1.on_b_a_write = self._orig_a_write
        self.machine.pia1.on_b_write = self._orig_b_write
        self.machine.pia1.write_ctrl = self._orig_b_ctrl
        self.machine = None

    # ------------------------------------------------------------- WAV law
    def to_wav(self, path, sample_rate=44100, t0=None, t1=None):
        """Synthesize a WAV from DAC + PB1 events.

        Hold-last-value steps; per-sample level =
        min(63, (dac if CB2 high else 0) + 63*PB1) [C gate law,
        S 1-bit level], then AC-couple by subtracting the running
        midpoint [S].  t0/t1 clamp the cycle window.
        """
        streams = [self.times, self.pb_times, self.ctrl_times]
        firsts = [s[0] for s in streams if s]
        if not firsts:
            # edge [S]: no events at all -> a valid silent WAV, not a
            # crash (user saving before any sound was recorded)
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sample_rate)
                w.writeframes(b"")
            return
        t0 = min(firsts) if t0 is None else t0
        lasts = [s[-1] for s in streams if s]
        t1 = max(lasts) if t1 is None else t1
        n_samples = int((t1 - t0) * sample_rate / CPU_HZ) + 1
        if n_samples <= 0 or n_samples > 400_000_000:
            raise ValueError("bad window: %d samples" % n_samples)

        # merged event streams: (cycle, kind, index) — advance
        # pointers while event cycle <= sample target
        events = []
        for i, (ct, v) in enumerate(zip(self.times, self.values)):
            events.append((ct, 0, i))
        for i, (ct, v) in enumerate(zip(self.pb_times, self.pb_values)):
            events.append((ct, 1, i))
        for i, (ct, v) in enumerate(zip(self.ctrl_times,
                                        self.ctrl_values)):
            events.append((ct, 2, i))
        events.sort()
        cur_dac = self.t0_dac
        cur_pb1 = self.t0_pb1
        cur_cb2 = self.t0_cb2
        samples = bytearray(n_samples)
        j = 0
        n = len(events)
        for k in range(n_samples):
            target_t = t0 + (k * CPU_HZ) // sample_rate
            while j < n and events[j][0] <= target_t:
                _, kind, idx = events[j]
                if kind == 0:
                    cur_dac = self.values[idx]
                elif kind == 1:
                    cur_pb1 = 1 if self.pb_values[idx] & 0x02 else 0
                else:
                    cur_cb2 = self.cb2_high(self.ctrl_values[idx])
                j += 1
            level = (cur_dac if cur_cb2 else 0) + 63 * cur_pb1
            samples[k] = min(63, level)

        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            # remove DC: value 0-63 -> signed around midpoint
            frames = bytearray()
            mid = 31.5
            scale = 32767 / 31.5
            for v in samples:
                s = int(round((v - mid) * scale))
                s = max(-32768, min(32767, s))
                frames += s.to_bytes(2, "little", signed=True)
            w.writeframes(bytes(frames))
        return n_samples
