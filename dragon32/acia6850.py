"""MC6850 ACIA stub for the Dragon 64."""

class ACIA6850:
    def __init__(self):
        self.status = 0x00
        self.data = 0x00

    def read_status(self):
        return self.status

    def read_data(self):
        return self.data

    def write_data(self, value):
        self.data = value & 0xFF

    def write_control(self, value):
        pass