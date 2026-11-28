#!/usr/bin/env python2

"""
    Dragon 32
    ~~~~~~~~~

    :created: 2014 by Jens Diemer - www.jensdiemer.de
    :copyleft: 2014 by the DragonPy team, see AUTHORS for more details.
    :license: GNU GPL v3 or above, see LICENSE for more details.
"""


import logging

from dragon32.core.gui import DragonTkinterGUI
from dragon32.core.machine import MachineGUI
from dragon32.Dragon32.periphery_dragon import Dragon32Periphery
from dragon32.Dragon64.config import Dragon64Cfg


log = logging.getLogger(__name__)


def run_Dragon64(cfg_dict):
    machine = MachineGUI(
        cfg=Dragon64Cfg(cfg_dict)
    )
    machine.run(
        PeripheryClass=Dragon32Periphery,
        GUI_Class=DragonTkinterGUI
    )
