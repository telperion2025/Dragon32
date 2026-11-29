"""S5: 6-bit DAC sound capture and WAV synthesis.

Laws [C, real-ROM SOUND 1,1 probe, docs/dragon32/s5-peripherals-notes.md]:
- The DAC is PIA1 A data bits PA2-PA7 ($FF20 write), 6-bit
  (value >> 2).  SOUND tone,duration writes a repeating 4-step
  pattern {126, 252, 126, 0} (~1296 cycles between writes for
  SOUND 1,1) via the ROM's audio routine.
- PIA1 PB1 is a second, 1-bit sound source [C port-tables];
  the analogue mix (MC14529 mux + sum node) is [TBD S7].

SoundOut records (cycle, dac_value) events, chained after any
existing PIA1 A write listener (e.g. cassette TapeOut), and
synthesizes a WAV with the stdlib `wave` module.
"""

import wave
from array import array

CPU_HZ = 894886  # NTSC 2/3 rate [C]


class SoundOut:
    """Sink for (cycle, dac_value) writes to the PIA1 A DAC."""

    def __init__(self):
        self.times = array("q")     # cpu cycle per DAC write
        self.values = bytearray()   # 6-bit DAC value (PA2-PA7)
        self.pb_times = array("q")  # PB write cycles (PB1 1-bit source)
        self.pb_values = bytearray()
        self.machine = None
        self._orig_a_write = None
        self._orig_b_write = None

    @property
    def events(self):
        return zip(self.times, self.values)

    def attach(self, machine):
        self.machine = machine
        self._orig_a_write = machine.pia1.on_b_a_write
        self._orig_b_write = machine.pia1.on_b_write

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

        machine.pia1.on_b_a_write = on_a_write
        machine.pia1.on_b_write = on_b_write

    def detach(self):
        self.machine.pia1.on_b_a_write = self._orig_a_write
        self.machine.pia1.on_b_write = self._orig_b_write
        self.machine = None

    # ------------------------------------------------------------- WAV law
    def to_wav(self, path, sample_rate=44100, t0=None, t1=None):
        """Synthesize a WAV from the DAC events.

        Hold-last-value DAC steps; AC-couple by subtracting the
        running midpoint (the real DAC is AC-coupled into the sound
        mux [S]).  t0/t1 clamp the cycle window.
        """
        if not self.times:
            raise ValueError("no DAC events recorded")
        times = self.times
        values = self.values
        t0 = times[0] if t0 is None else t0
        t1 = times[-1] if t1 is None else t1
        n_samples = int((t1 - t0) * sample_rate / CPU_HZ) + 1
        if n_samples <= 0 or n_samples > 400_000_000:
            raise ValueError("bad window: %d samples" % n_samples)

        # precompute per-sample DAC value by stepping events
        samples = bytearray(n_samples)  # store 0-63 per sample
        i = 0
        cur = values[0]
        n = len(times)
        for k in range(n_samples):
            target_t = t0 + (k * CPU_HZ) // sample_rate
            while i < n and times[i] <= target_t:
                cur = values[i]
                i += 1
            samples[k] = cur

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
