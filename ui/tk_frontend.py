"""Tkinter frontend for the Dragon 32 emulator."""

import queue
import threading
import tkinter as tk

from dragon32.core.machine import Machine
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32Periphery
from dragon32.Dragon32.MC6847 import MC6847_TextModeCanvas
from dragon32.Dragon32.keyboard_map import add_to_input_queue, inkey_from_tk_event


def main():
    cfg = Dragon32Cfg({
        "verbosity": None, "display_cycle": False, "trace": None,
        "bus_socket_host": None, "bus_socket_port": None,
        "ram": None, "rom": None, "max_ops": None, "use_bus": False,
    })
    user_input_queue = queue.Queue()

    root = tk.Tk()
    root.title("Dragon 32")

    canvas_widget = MC6847_TextModeCanvas(root)
    canvas_widget.canvas.pack()

    def display_callback(cpu_cycles, op_address, address, value):
        canvas_widget.write_byte(cpu_cycles, op_address, address, value)
        return value

    machine = Machine(cfg, Dragon32Periphery, display_callback, user_input_queue)
    cpu = machine.cpu
    periphery = machine.periphery

    # Boot
    cpu.test_run(start=cpu.program_counter.value, end=cfg.STARTUP_END_ADDR)

    def on_key(event):
        try:
            key = inkey_from_tk_event(event)
            if key is not None:
                add_to_input_queue(user_input_queue, key)
        except Exception:
            pass

    root.bind("<Key>", on_key)

    def run_cpu():
        while getattr(cpu, "running", True):
            try:
                cpu.get_and_call_next_op()
            except Exception:
                break

    t = threading.Thread(target=run_cpu, daemon=True)
    t.start()

    root.mainloop()
    cpu.running = False


if __name__ == "__main__":
    main()