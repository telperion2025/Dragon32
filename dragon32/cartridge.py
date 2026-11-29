"""Cartridge support for the Dragon 32."""

import os


def mount_cartridge(machine, path):
    with open(path, "rb") as f:
        data = f.read()
    addr = 0xC000
    for b in data:
        if addr > 0xFEFF:
            break
        machine.cpu.memory.write_byte(addr, b)
        addr += 1
    machine.cartridge_path = path
    machine.cartridge_loaded = True
    return True
