"""Tkinter frontend for the Dragon 32 emulator."""

from dragon32.core.machine import MachineGUI
from dragon32.core.gui import DragonTkinterGUI
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32Periphery


def main():
    cfg = Dragon32Cfg({
        "verbosity": None, "display_cycle": False, "trace": None,
        "bus_socket_host": None, "bus_socket_port": None,
        "ram": None, "rom": None, "max_ops": None, "use_bus": False,
    })
    MachineGUI(cfg).run(PeripheryClass=Dragon32Periphery, GUI_Class=DragonTkinterGUI)


if __name__ == "__main__":
    main()