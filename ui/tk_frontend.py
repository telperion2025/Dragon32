# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Tkinter frontend for OUR dragon/ Dragon 32 emulator (S7).

`python3 -m ui.tk_frontend` (the design-spec S7 entry point).
Drives the from-scratch machine layer: DragonMachine + m6809 core,
VDG framebuffer, real keyboard matrix.  The vendored DragonPy GUI
remains available separately via `python3 -m dragon32` (oracle).

tkinter is imported lazily inside main() so the module is importable
(and testable) headless; all logic lives in dragon/frontend.py.
The Dragon's 60 Hz frame law runs one machine frame per ~17 ms GUI
tick; the canvas redraws every other frame (30 Hz) via bulk
PhotoImage.put rows.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dragon.frontend as core
from dragon.machine import FRAME_CYCLES
from dragon.vdg import RGB


def build_rgb_table(machine):
    """'#rrggbb' strings for the 9 palette indices."""
    return ["#%02x%02x%02x" % rgb for rgb in RGB]


class DragonTkFrontend:
    TICK_MS = core.TICK_MS
    REDRAW_EVERY = 2   # redraw the canvas every N machine frames

    def __init__(self, machine, rom2_path=None):
        import tkinter as tk
        self.tk = tk
        self.m = machine
        self.paused = False
        self.step_once = False
        self.frame_count = 0
        self.palette = build_rgb_table(machine)

        self.root = tk.Tk()
        self.root.title("Dragon 32 (dragon/ core)")
        self.photo = tk.PhotoImage(width=256, height=192)
        self.label = tk.Label(self.root, image=self.photo, bg="black")
        # keep a reference so the image is not collected
        self.label.image = self.photo
        self.label.pack()

        self.root.bind("<KeyPress>", self.on_press)
        self.root.bind("<KeyRelease>", self.on_release)
        self.root.title("Dragon 32" + (" 64" if machine.rom2 else ""))
        self.build_monitor()

    # ------------------------------------------------------------ monitor
    def build_monitor(self):
        tk = self.tk
        mon = tk.Toplevel(self.root)
        mon.title("Monitor")
        self.mon = mon
        self.mon_text = tk.Text(mon, width=44, height=4,
                                font=("Menlo", 11), state="disabled")
        self.mon_text.pack()
        bar = tk.Frame(mon)
        bar.pack(fill="x")
        self.pause_btn = tk.Button(bar, text="Pause", command=self.toggle_pause)
        self.pause_btn.pack(side="left")
        tk.Button(bar, text="Step", command=self.do_step).pack(side="left")
        tk.Button(bar, text="Reset", command=self.reset).pack(side="left")
        self.mem_var = tk.StringVar(value="0400")
        ent = tk.Entry(bar, textvariable=self.mem_var, width=6)
        ent.pack(side="left")
        tk.Button(bar, text="Peek", command=self.update_mem).pack(side="left")
        self.mem_text = tk.Text(mon, width=64, height=8,
                                font=("Menlo", 10), state="disabled")
        self.mem_text.pack()

    def update_mem(self):
        try:
            base = int(self.mem_var.get(), 16)
        except ValueError:
            return
        self.mem_text.configure(state="normal")
        self.mem_text.delete("1.0", "end")
        self.mem_text.insert("1.0", core.hex_dump(self.m, base))
        self.mem_text.configure(state="disabled")

    def refresh_monitor(self):
        self.mon_text.configure(state="normal")
        self.mon_text.delete("1.0", "end")
        self.mon_text.insert("1.0", core.monitor_text(self.m))
        self.mon_text.configure(state="disabled")

    # ------------------------------------------------------------- controls
    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.configure(
            text="Resume" if self.paused else "Pause")

    def do_step(self):
        self.step_once = True
        self.paused = True
        self.pause_btn.configure(text="Resume")

    def reset(self):
        self.m.reset()
        self.m.frames = 0
        self.m._frame_end = self.m.cpu.cycles + FRAME_CYCLES

    # ------------------------------------------------------------- keyboard
    def on_press(self, event):
        names = core.key_events(event.char, event.keysym)
        if names:
            core.press(self.m, names)

    def on_release(self, event):
        names = core.key_events(event.char, event.keysym)
        if names:
            core.release(self.m, names)

    # -------------------------------------------------------------- render
    def draw_screen(self):
        frame, mode = self.m.framebuffer()
        rows = []
        b = self.palette[frame.border]
        for y in range(192):
            base = y * 256
            rows.append("{" + " ".join(
                self.palette[frame.px[base + x]] for x in range(256)) + "}")
        self.photo.put("\n".join(rows))

    # ---------------------------------------------------------------- loop
    def tick(self):
        if self.step_once:
            self.m.run_frames(1)
            self.step_once = False
            self.draw_screen()
            self.refresh_monitor()
        elif not self.paused:
            self.m.run_frames(core.frames_per_tick(False))
            self.frame_count += 1
            if self.frame_count % self.REDRAW_EVERY == 0:
                self.draw_screen()
            self.refresh_monitor()
        self.root.after(self.TICK_MS, self.tick)

    def run(self):
        # initial paint + kick the loop; ESC quits
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.draw_screen()
        self.update_mem()
        self.root.after(self.TICK_MS, self.tick)
        self.root.mainloop()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    rom2 = None
    if "--d64" in argv:
        argv.remove("--d64")
        rom2 = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "roms", "d64_2.rom.b64")
        rom1 = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "roms", "d64_1.rom.b64")
    else:
        rom1 = None
    machine = core.load_machine(rom_path=rom1, rom2_path=rom2)
    DragonTkFrontend(machine, rom2_path=rom2).run()


if __name__ == "__main__":
    main()
