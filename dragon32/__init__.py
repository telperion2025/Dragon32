"""
    dragon32
    Emulator for 6809 CPU based system like Dragon 32 / CoCo written in Python...
"""


from dragon32 import constants
from dragon32.CoCo.config import CoCo2bCfg
from dragon32.CoCo.machine import run_CoCo2b
from dragon32.core.configs import machine_dict
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.machine import run_Dragon32
from dragon32.Dragon64.config import Dragon64Cfg
from dragon32.Dragon64.machine import run_Dragon64
from dragon32.Multicomp6809.config import Multicomp6809Cfg
from dragon32.Multicomp6809.machine import run_Multicomp6809
from dragon32.sbc09.config import SBC09Cfg
from dragon32.sbc09.machine import run_sbc09
from dragon32.Simple6809.config import Simple6809Cfg
from dragon32.Simple6809.machine import run_Simple6809
from dragon32.vectrex.config import VectrexCfg
from dragon32.vectrex.machine import run_Vectrex


# See https://packaging.python.org/en/latest/specifications/version-specifiers/
__version__ = '0.9.3'
__author__ = 'Jens Diemer <git@jensdiemer.de>'


machine_dict.register(constants.DRAGON32, (run_Dragon32, Dragon32Cfg), default=True)
machine_dict.register(constants.DRAGON64, (run_Dragon64, Dragon64Cfg))
machine_dict.register(constants.COCO2B, (run_CoCo2b, CoCo2bCfg))
machine_dict.register(constants.SBC09, (run_sbc09, SBC09Cfg))
machine_dict.register(constants.SIMPLE6809, (run_Simple6809, Simple6809Cfg))
machine_dict.register(constants.MULTICOMP6809, (run_Multicomp6809, Multicomp6809Cfg))
machine_dict.register(constants.VECTREX, (run_Vectrex, VectrexCfg))
