"""Headless instruction trace for the Dragon 32 emulator."""

import queue
import sys

from dragon32.core.machine import Machine
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32PeripheryUnittest


def main(n=200):
    cfg = Dragon32Cfg({
        "verbosity": None, "display_cycle": False, "trace": None,
        "bus_socket_host": None, "bus_socket_port": None,
        "ram": None, "rom": None, "max_ops": None, "use_bus": False,
    })
    m = Machine(cfg, Dragon32PeripheryUnittest, None, queue.Queue())
    cpu = m.cpu
    per = m.periphery
    per.setUp()
    # boot
    cpu.test_run(start=cpu.program_counter.value, end=cfg.STARTUP_END_ADDR)

    for _ in range(n):
        pc = cpu.program_counter.value
        a = cpu.accu_a.value
        b = cpu.accu_b.value
        cc = cpu.get_cc_value()
        x = cpu.index_x.value
        y = cpu.index_y.value
        u = cpu.user_stack_pointer.value
        s = cpu.system_stack_pointer.value
        print(f"{pc:04x}| ... a={a:02x} b={b:02x} cc={cc:02x} x={x:04x} y={y:04x} u={u:04x} s={s:04x}")
        cpu.get_and_call_next_op()


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    main(n)