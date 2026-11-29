"""Minimal Tkinter frontend for the Dragon 32 emulator."""

import queue
import threading
import tkinter as tk
from tkinter import scrolledtext

from dragon32.core.machine import Machine
from dragon32.Dragon32.config import Dragon32Cfg
from dragon32.Dragon32.periphery_dragon import Dragon32PeripheryUnittest


def main():
    cfg = Dragon32Cfg({
        "verbosity": None,
        "display_cycle": False,
        "trace": None,
        "bus_socket_host": None,
        "bus_socket_port": None,
        "ram": None,
        "rom": None,
        "max_ops": None,
        "use_bus": False,
    })
    user_input_queue = queue.Queue()
    machine = Machine(cfg, Dragon32PeripheryUnittest, None, user_input_queue)
    cpu = machine.cpu
    periphery = machine.periphery
    periphery.setUp()

    # Boot
    cpu.test_run(start=cpu.program_counter.value, end=cfg.STARTUP_END_ADDR)

    root = tk.Tk()
    root.title("Dragon 32")

    text = scrolledtext.ScrolledText(root, width=40, height=20, font=("Courier", 12))
    text.pack()

    entry = tk.Entry(root)
    entry.pack(fill=tk.X)

    def send(event=None):
        line = entry.get()
        entry.delete(0, tk.END)
        periphery.add_to_input_queue(line + "\r")

    entry.bind("<Return>", send)

    def update():
        try:
            lines = periphery.output_lines
            text.delete("1.0", tk.END)
            text.insert(tk.END, "\n".join(lines))
        except Exception:
            pass
        root.after(100, update)

    def run_cpu():
        while getattr(cpu, "running", True):
            try:
                cpu.get_and_call_next_op()
            except Exception:
                break

    t = threading.Thread(target=run_cpu, daemon=True)
    t.start()

    update()
    root.mainloop()
    cpu.running = False


if __name__ == "__main__":
    main()
