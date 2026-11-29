from dragon32.Dragon32.config import Dragon32Cfg


class Dragon64Cfg(Dragon32Cfg):
    MACHINE_NAME = "Dragon 64"
    RAM_END = 0xFFFF
PY