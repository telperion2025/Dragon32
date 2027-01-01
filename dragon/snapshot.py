# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""S5: versioned machine state snapshots.

State is a plain JSON-serialisable dict (RAM/ROM bytes in base64)
with a format version and the ROM pinned by SHA-256 digest (the
QL/Ace snapshot pattern from the house design spec).  Restoring a
snapshot taken from a different ROM image raises.

Covers: CPU (all registers, interrupt lines, CWAI/SYNC wait,
pending NMI, cycle counter), SAM, both PIAs, keyboard, RAM, frame
scheduler state.  Cassette/sound/joystick/printer attachments are
external devices: detach them before saving [S].
"""

import base64
import hashlib
import json

SNAPSHOT_VERSION = 1


def _pia_state(pia):
    return {
        "a_ctrl": pia.a_ctrl, "b_ctrl": pia.b_ctrl,
        "a_data": pia.a_data, "b_data": pia.b_data,
        "a_ddr": pia.a_ddr, "b_ddr": pia.b_ddr,
        "a_c1_flag": pia.a_c1_flag, "b_c1_flag": pia.b_c1_flag,
    }


def _pia_load(pia, st):
    pia.a_ctrl = st["a_ctrl"]
    pia.b_ctrl = st["b_ctrl"]
    pia.a_data = st["a_data"]
    pia.b_data = st["b_data"]
    pia.a_ddr = st["a_ddr"]
    pia.b_ddr = st["b_ddr"]
    pia.a_c1_flag = st["a_c1_flag"]
    pia.b_c1_flag = st["b_c1_flag"]


def save(machine):
    """Snapshot the machine state to a JSON-serialisable dict."""
    cpu = machine.cpu
    rom_digest = hashlib.sha256(machine.rom).hexdigest()
    st = {
        "version": SNAPSHOT_VERSION,
        "rom_sha256": rom_digest,
        "ram": base64.b64encode(bytes(machine.ram)).decode("ascii"),
        "cpu": {
            "cc": cpu.cc, "a": cpu.a, "b": cpu.b, "dp": cpu.dp,
            "x": cpu.x, "y": cpu.y, "u": cpu.u, "s": cpu.s, "pc": cpu.pc,
            "irq_line": cpu.irq_line, "firq_line": cpu.firq_line,
            "nmi_line": cpu.nmi_line, "nmi_pending": cpu._nmi_pending,
            "waiting": cpu.waiting, "cycles": cpu.cycles,
        },
        "sam": {
            "vdg_mode": machine.sam.vdg_mode,
            "display_offset": machine.sam.display_offset,
            "mpu_rate": machine.sam.mpu_rate,
            "ram_size": machine.sam.ram_size,
            "map_type": machine.sam.map_type,
        },
        "pia0": _pia_state(machine.pia0),
        "pia1": _pia_state(machine.pia1),
        "keyboard_held": sorted(machine.keyboard.held),
        "frames": machine.frames,
        "frame_end": machine._frame_end,
        "cartridge": None if machine.cartridge is None else {
            "base": machine.cartridge.base,
            "rom": base64.b64encode(machine.cartridge.rom).decode("ascii"),
        },
    }
    if machine.rom2 is not None:
        st["rom2_sha256"] = hashlib.sha256(machine.rom2).hexdigest()
        st["acia"] = {
            "control": machine.acia.control,
            "command": machine.acia.command,
            "rx_byte": machine.acia.rx_byte,
            "rx_overrun": machine.acia.rx_overrun,
            "parity_error": machine.acia.parity_error,
            "framing_error": machine.acia.framing_error,
            "tx_irq": machine.acia.tx_irq,
        }
    return st


def save_json(machine, path):
    with open(path, "w") as f:
        json.dump(save(machine), f)


def load(machine, state):
    """Restore a snapshot dict into the machine."""
    if state.get("version") != SNAPSHOT_VERSION:
        raise ValueError("unsupported snapshot version: %r"
                         % state.get("version"))
    digest = hashlib.sha256(machine.rom).hexdigest()
    if state["rom_sha256"] != digest:
        raise ValueError("snapshot ROM digest mismatch: snapshot %s, "
                         "machine %s" % (state["rom_sha256"], digest))
    if "rom2_sha256" in state:
        if machine.rom2 is None:
            raise ValueError("snapshot expects a second ROM (D64); "
                             "machine has none")
        digest2 = hashlib.sha256(machine.rom2).hexdigest()
        if state["rom2_sha256"] != digest2:
            raise ValueError("snapshot ROM 2 digest mismatch: snapshot %s, "
                             "machine %s" % (state["rom2_sha256"], digest2))
        if "acia" in state:
            acia = state["acia"]
            machine.acia.control = acia["control"]
            machine.acia.command = acia["command"]
            machine.acia.rx_byte = acia["rx_byte"]
            machine.acia.rx_overrun = acia["rx_overrun"]
            machine.acia.parity_error = acia["parity_error"]
            machine.acia.framing_error = acia["framing_error"]
            machine.acia.tx_irq = acia["tx_irq"]
    ram = base64.b64decode(state["ram"])
    if len(ram) != len(machine.ram):
        raise ValueError("snapshot RAM size %d != machine RAM size %d"
                         % (len(ram), len(machine.ram)))
    machine.ram[:] = ram

    cpu = machine.cpu
    c = state["cpu"]
    cpu.cc = c["cc"]
    cpu.a = c["a"]
    cpu.b = c["b"]
    cpu.dp = c["dp"]
    cpu.x = c["x"]
    cpu.y = c["y"]
    cpu.u = c["u"]
    cpu.s = c["s"]
    cpu.pc = c["pc"]
    cpu.irq_line = c["irq_line"]
    cpu.firq_line = c["firq_line"]
    cpu.nmi_line = c["nmi_line"]
    cpu._nmi_pending = c["nmi_pending"]
    cpu.waiting = c["waiting"]
    cpu.cycles = c["cycles"]

    s = state["sam"]
    machine.sam.vdg_mode = s["vdg_mode"]
    machine.sam.display_offset = s["display_offset"]
    machine.sam.mpu_rate = s["mpu_rate"]
    machine.sam.ram_size = s["ram_size"]
    machine.sam.map_type = s["map_type"]

    _pia_load(machine.pia0, state["pia0"])
    _pia_load(machine.pia1, state["pia1"])
    machine.keyboard.held = set(tuple(p) for p in state["keyboard_held"])
    machine.frames = state["frames"]
    machine._frame_end = state["frame_end"]
    cart = state.get("cartridge")
    if cart is None:
        machine.cartridge = None
    else:
        from dragon.cartridge import Cartridge
        machine.cartridge = Cartridge(
            base64.b64decode(cart["rom"]), base=cart["base"])
    machine._update_irq()


def load_json(machine, path):
    with open(path) as f:
        load(machine, json.load(f))
