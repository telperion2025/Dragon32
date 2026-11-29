from dragon32.Dragon32.periphery_dragon import Dragon32Periphery
from dragon32.acia6850 import ACIA6850


class Dragon64Periphery(Dragon32Periphery):
    def __init__(self, cfg, cpu, memory, display_callback, user_input_queue):
        super().__init__(cfg, cpu, memory, display_callback, user_input_queue)
        self.acia = ACIA6850()
        memory.add_read_byte_callback(lambda c, o, a: self.acia.read_status(), 0xff04)
        memory.add_write_byte_callback(lambda c, o, a, v: self.acia.write_data(v), 0xff04)
        memory.add_read_byte_callback(lambda c, o, a: self.acia.read_data(), 0xff05)
PY