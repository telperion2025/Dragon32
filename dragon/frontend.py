# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S7: frontend support layer for OUR dragon/ machine (no tkinter).

Everything the Tkinter frontend needs that is testable headless:
ROM loading, host-key to Dragon-matrix mapping, real-time pacing,
monitor snapshots and memory dumps.  The Tk shell (ui/tk_frontend.py)
stays thin and imports this module, so the whole logic layer runs in
CI/sandbox without a display (house doctrine: stdlib only, and the
vendored DragonPy package is never imported).

Pacing law [C]: one machine frame == one video frame == one FS edge
(machine.step() raises it at FRAME_CYCLES SAM-clock boundaries),
i.e. 60 Hz; a real-time GUI runs run_frames(1) per ~16.7 ms tick.
"""

import base64
import os

from dragon.machine import DragonMachine

HERE = os.path.dirname(os.path.abspath(__file__))
ROM_B64 = os.path.join(HERE, "..", "roms", "d32.rom.b64")
ROM_MD5 = "3420b96031078a4ef408cad7bf21a33f"

D32_MD5 = ROM_MD5
D64_ROM1_MD5 = "5f0bee59710e55f5880e74890912ed78"
D64_ROM2_MD5 = "fd91edce7be5e7c2d88e46b76956a8aa"


def _decode_b64(path):
    with open(path, "rb") as f:
        return base64.b64decode(b"".join(f.read().split()))


def _load_rom(path_or_b64):
    """Read a binary ROM, decoding the committed base64 images when
    the path ends in .b64 (github-app-safe binary storage)."""
    if path_or_b64.endswith(".b64"):
        return _decode_b64(path_or_b64)
    with open(path_or_b64, "rb") as f:
        return f.read()


def load_machine(rom_path=None, ram_size=0x8000, rom2_path=None):
    """Build a DragonMachine from the committed ROM images (md5-pinned
    like every test), or from caller-supplied binary/base64 ROM files."""
    import hashlib
    rom = _decode_b64(ROM_B64) if rom_path is None else _load_rom(rom_path)
    expect = D64_ROM1_MD5 if rom2_path else D32_MD5
    if hashlib.md5(rom).hexdigest() != expect:
        raise ValueError("unexpected ROM image")
    rom2 = None
    if rom2_path is not None:
        rom2 = _load_rom(rom2_path)
        if hashlib.md5(rom2).hexdigest() != D64_ROM2_MD5:
            raise ValueError("unexpected ROM 2 image")
        ram_size = max(ram_size, 0x10000)
    return DragonMachine(rom, ram_size=ram_size, rom2=rom2)


# ------------------------------------------------- host key -> matrix law

# Host keys we accept, to Dragon key names plus a SHIFT requirement.
# The Dragon ROM types uppercase letters unshifted [C keyboard law],
# so host letters map directly.  Punctuation follows the Dragon layout:
# shifted 2 = ", shifted 3 = #, shifted - = =, etc. (type_line grammar).
# Corrected to the traced Dragon shift law [C, PRINT{k} echo probe
# through the real ROM]: SHIFT+1..9 = ! " # $ % & ' ( ), SHIFT+0 and
# SHIFT+@ type nothing, SHIFT+, . - ; : / = < > = + * ?.
_HOST_SHIFTED = {
    "!": "1", '"': "2", "#": "3", "$": "4", "%": "5",
    "&": "6", "'": "7", "(": "8", ")": "9",
    "=": "-", "<": ",", ">": ".", "+": ";",
    "*": ":", "?": "/",
}

_HOST_PLAIN = set("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                 "abcdefghijklmnopqrstuvwxyz@ ;:,-./") | {" "}

_HOST_SPECIAL = {
    "Return": "ENTER", "KP_Enter": "ENTER",
    "Escape": "BREAK", "Clear": "CLEAR",
    "Up": "UP", "Down": "DOWN", "Left": "LEFT", "Right": "RIGHT",
    "space": " ",
}


def key_events(ch, keysym=None):
    """Host input -> list of Dragon key NAMES to press together.

    Returns a list like ["SHIFT", "2"], or [] when the key is not on
    the Dragon matrix (ignored).  `ch` is the event character (may be
    lowercase), `keysym` the Tk keysym for specials (Return, arrows).
    """
    from dragon.keyboard import KEY_MATRIX
    if keysym:
        if keysym in _HOST_SPECIAL:
            return [_HOST_SPECIAL[keysym]]
        if keysym == "Shift_L" or keysym == "Shift_R":
            return ["SHIFT"]
        if len(ch or "") != 1:
            return []
    ch = (ch or "").upper()
    if ch in _HOST_SHIFTED:
        return ["SHIFT", _HOST_SHIFTED[ch]]
    if ch in _HOST_PLAIN:
        if ch == " ":
            return [" "]
        name = ch.upper()
        return [name] if name in KEY_MATRIX else []
    return []


def press(machine, names):
    """Press (down) a group of Dragon key names on the matrix."""
    from dragon.keyboard import KEY_MATRIX
    for n in names:
        machine.keyboard.down(*KEY_MATRIX[n])


def release(machine, names):
    from dragon.keyboard import KEY_MATRIX
    for n in names:
        machine.keyboard.up(*KEY_MATRIX[n])


# ------------------------------------------------------------- pacing law

TICK_MS = 17  # ~60 Hz GUI tick; one machine frame per tick [C]


def frames_per_tick(paused):
    """Machine frames to run per GUI tick (real-time law: 1 = 60 Hz)."""
    return 0 if paused else 1


# ------------------------------------------------------- monitor window

def monitor_snapshot(machine):
    """Register/state snapshot for the Monitor window (pure dict)."""
    c = machine.cpu
    return {
        "pc": c.pc, "a": c.a, "b": c.b, "cc": c.cc, "dp": c.dp,
        "x": c.x, "y": c.y, "u": c.u, "s": c.s,
        "cycles": c.cycles,
        "frames": machine.frames,
        "irq": bool(c.irq_line), "firq": bool(c.firq_line),
        "nmi": bool(c.nmi_line),
        "map_type": machine.sam.map_type,
        "vdg": machine.vdg_mode_name(),
        "rom2": machine.rom2 is not None and machine.selected_rom() is machine.rom2,
        "cart": machine.cartridge is not None,
    }


def monitor_text(machine):
    """Monitor window body text, one refresh tick's worth."""
    st = monitor_snapshot(machine)
    return ("PC=%04X A=%02X B=%02X CC=%02X DP=%02X\n"
            "X=%04X Y=%04X U=%04X S=%04X\n"
            "frames=%d cycles=%d IRQ=%d FIRQ=%d NMI=%d\n"
            "map=%d VDG=%s ROM2=%s cart=%s"
            % (st["pc"], st["a"], st["b"], st["cc"], st["dp"],
               st["x"], st["y"], st["u"], st["s"],
               st["frames"], st["cycles"],
               st["irq"], st["firq"], st["nmi"],
               st["map_type"], st["vdg"],
               "yes" if st["rom2"] else "no",
               "yes" if st["cart"] else "no"))


def hex_dump(machine, base, rows=8, cols=16):
    """Memory window text: `rows` lines of `cols` bytes from `base`."""
    lines = []
    for r in range(rows):
        a = (base + r * cols) & 0xFFFF
        data = [machine.read((a + i) & 0xFFFF) for i in range(cols)]
        hexpart = " ".join("%02X" % v for v in data)
        asc = "".join(chr(v) if 0x20 <= v < 0x7F else "."
                      for v in data)
        lines.append("%04X  %s  %s" % (a, hexpart, asc))
    return "\n".join(lines)
