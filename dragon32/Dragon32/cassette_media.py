"""Cassette media containers (.cas / .wav) for the Dragon 32."""

import math
import os
import struct
import wave


def bytes_to_bits(data):
    """Convert captured bytes to a bit stream (10 bits per byte: start + 8 data LSB-first + stop)."""
    bits = []
    for byte in data:
        bits.append(0)  # start bit
        for i in range(8):
            bits.append((byte >> i) & 1)
        bits.append(1)  # stop bit
    return bits


def bits_to_bytes(bits):
    """Convert a bit stream back to bytes, stripping start/stop bits."""
    out = bytearray()
    i = 0
    n = len(bits)
    while i + 10 <= n:
        if bits[i] == 0 and bits[i + 9] == 1:
            byte = 0
            for j in range(8):
                byte |= bits[i + 1 + j] << j
            out.append(byte)
            i += 10
        else:
            i += 1
    return bytes(out)


def read_cas(path):
    with open(path, "rb") as f:
        return f.read()


def write_cas(path, data):
    with open(path, "wb") as f:
        f.write(data)


def write_wav(path, data, sample_rate=11025):
    """Encode bytes as 1200/2400 Hz FSK into a WAV file."""
    bits = bytes_to_bits(data)
    samples = []
    bit_duration = 1.0 / 1200.0
    samples_per_bit = int(sample_rate * bit_duration)
    for bit in bits:
        freq = 1200.0 if bit == 0 else 2400.0
        cycles = 1 if bit == 0 else 2
        for k in range(samples_per_bit):
            t = k / sample_rate
            # one or two full cycles
            val = math.sin(2 * math.pi * freq * t)
            samples.append(int(val * 32767))
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        for s in samples:
            w.writeframes(struct.pack("<h", s))


def read_wav(path):
    """Decode a FSK WAV file back to bytes."""
    with wave.open(path, "r") as w:
        n = w.getnframes()
        raw = w.readframes(n)
        sr = w.getframerate()
    samples = struct.unpack("<%dh" % (len(raw) // 2), raw)
    bits = []
    bit_duration = 1.0 / 1200.0
    spb = int(sr * bit_duration)
    i = 0
    while i + spb <= len(samples):
        window = samples[i:i + spb]
        # count zero crossings
        crossings = 0
        prev = window[0] >= 0
        for v in window[1:]:
            cur = v >= 0
            if cur != prev:
                crossings += 1
                prev = cur
        # 0 bit ~2 crossings, 1 bit ~4 crossings
        bit = 1 if crossings > 3 else 0
        bits.append(bit)
        i += spb
    return bits_to_bytes(bits)
