"""6-bit DAC for the Dragon 32."""

class DAC:
    def __init__(self):
        self.value = 0

    def write(self, value):
        self.value = value & 0x3F