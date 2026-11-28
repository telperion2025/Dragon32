#!/usr/bin/env python2

"""
    Dragon 32
    ~~~~~~~~~

    :created: 2014 by Jens Diemer - www.jensdiemer.de
    :copyleft: 2014 by the DragonPy team, see AUTHORS for more details.
    :license: GNU GPL v3 or above, see LICENSE for more details.
"""


import logging

from dragon32.CoCo.config import CoCo2bCfg
from dragon32.CoCo.periphery_coco import CoCoPeriphery
from dragon32.core.gui import DragonTkinterGUI
from dragon32.core.machine import MachineGUI


log = logging.getLogger(__name__)


def run_CoCo2b(cfg_dict):
    machine = MachineGUI(
        cfg=CoCo2bCfg(cfg_dict)
    )
    machine.run(
        PeripheryClass=CoCoPeriphery,
        GUI_Class=DragonTkinterGUI
    )
