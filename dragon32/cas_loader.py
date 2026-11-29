"""Loader for Dragon/CoCo .cas cassette images."""

import os


def parse_cas(data):
    """Parse a .cas image into (filename, list of (load_addr, payload_bytes), exec_addr)."""
    blocks = []
    filename = None
    exec_addr = None
    i = 0
    n = len(data)
    # skip leading leader bytes
    while i < n and data[i] == 0x55:
        i += 1
    while i < n:
        if data[i] != 0x3C:
            i += 1
            continue
        i += 1
        if i >= n:
            break
        block_type = data[i]
        i += 1
        if i >= n:
            break
        length = data[i]
        i += 1
        payload = data[i:i + length]
        i += length
        if i >= n:
            break
        checksum = data[i]
        i += 1
        if block_type == 0x00:
            # filename block: payload starts with filename (8 bytes?) then zeros
            name_bytes = payload[:8]
            filename = name_bytes.split(b"\x00")[0].decode("ascii", errors="replace").strip()
            # exec address sometimes in last 2 bytes
            if length >= 10:
                exec_addr = payload[-2] * 256 + payload[-1]
        elif block_type == 0x01:
            if len(payload) >= 2:
                load_addr = payload[0] * 256 + payload[1]
                blocks.append((load_addr, payload[2:]))
        elif block_type == 0xFF:
            if len(payload) >= 2:
                exec_addr = payload[0] * 256 + payload[1]
        # skip leader to next sync
        while i < n and data[i] == 0x55:
            i += 1
    return filename, blocks, exec_addr


def load_cas(machine, path):
    with open(path, "rb") as f:
        data = f.read()
    filename, blocks, exec_addr = parse_cas(data)
    for load_addr, payload in blocks:
        addr = load_addr
        for b in payload:
            if 0 <= addr <= 0xFFFF:
                machine.cpu.memory.write_byte(addr, b)
            addr += 1
    if exec_addr is not None:
        machine.cpu.program_counter.set(exec_addr)
    machine.loaded_cas = path
    return filename, exec_addr