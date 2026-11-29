"""Joystick comparators for the Dragon 32."""

class Joystick:
    def __init__(self):
        self.x = 0
        self.y = 0
        self.fire = False

    def read_axis(self, axis):
        return 0
PY