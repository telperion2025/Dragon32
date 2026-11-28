"""
    DragonPy
    ========

    :created: 2014 by Jens Diemer - www.jensdiemer.de
    :copyleft: 2014 by the DragonPy team, see AUTHORS for more details.
    :license: GNU GPL v3 or above, see LICENSE for more details.
"""


import logging

from dragon32.core.machine import MachineGUI
from dragon32.vectrex.config import VectrexCfg
from dragon32.vectrex.periphery import VectrexPeriphery
from dragon32.vectrex.vectrex_gui import VectrexGUI


log = logging.getLogger(__name__)


def run_Vectrex(cfg_dict):
    machine = MachineGUI(
        cfg=VectrexCfg(cfg_dict)
    )
    machine.run(
        PeripheryClass=VectrexPeriphery,
        GUI_Class=VectrexGUI
    )


# ------------------------------------------------------------------------------
