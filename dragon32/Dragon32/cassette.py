"""Virtual cassette device for the Dragon 32."""

import os

from dragon32.Dragon32.cassette_media import (
    bytes_to_bits,
    read_cas,
    read_wav,
    write_cas,
    write_wav,
)


class CassetteDevice:
    def __init__(self, machine, base_name="cassette"):
        self.machine = machine
        self.base_name = base_name
        self.cas_path = base_name + ".cas"
        self.wav_path = base_name + ".wav"
        self.output = bytearray()
        self.input_bits = []

    def on_write(self, byte):
        self.output.append(byte)

    def _flush_output(self):
        if not self.output:
            return
        data = bytes(self.output)
        write_cas(self.cas_path, data)
        write_wav(self.wav_path, data)
        self.input_bits = bytes_to_bits(data)
        self.output.clear()

    def _ensure_input(self):
        if self.input_bits:
            return
        if self.output:
            self._flush_output()
            return
        # Try loading from existing files.
        if os.path.exists(self.cas_path):
            data = read_cas(self.cas_path)
            self.input_bits = bytes_to_bits(data)
        elif os.path.exists(self.wav_path):
            data = read_wav(self.wav_path)
            self.input_bits = bytes_to_bits(data)

    def on_read_bit(self, cpu):
        self._ensure_input()
        if self.input_bits:
            bit = self.input_bits.pop(0)
        else:
            bit = 1
        cc = cpu.get_cc_value()
        if bit:
            cpu.set_cc(cc | 1)
        else:
            cpu.set_cc(cc & ~1)
        cpu.accu_b.set(0x80 if bit else 0x00)
