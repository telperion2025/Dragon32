"""Centronics printer port capture for the Dragon 32."""

import os


class PrinterCapture:
    def __init__(self, path="printer.txt"):
        self.path = path
        self.buffer = bytearray()

    def write_byte(self, value):
        self.buffer.append(value & 0xFF)
        with open(self.path, "ab") as f:
            f.write(bytes([value & 0xFF]))

    def close(self):
        pass