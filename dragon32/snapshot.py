"""Versioned state snapshots for the Dragon 32 emulator."""

import hashlib
import os
import pickle

SNAPSHOT_VERSION = 1


def rom_sha256(rom_bytes):
    return hashlib.sha256(rom_bytes).hexdigest()


def save_snapshot(path, machine, rom_bytes):
    state = machine.cpu.get_state()
    data = {
        "version": SNAPSHOT_VERSION,
        "rom_sha256": rom_sha256(rom_bytes),
        "state": state,
    }
    with open(path, "wb") as f:
        pickle.dump(data, f)


def load_snapshot(path, machine, rom_bytes):
    with open(path, "rb") as f:
        data = pickle.load(f)
    if data.get("version") != SNAPSHOT_VERSION:
        raise ValueError("Unsupported snapshot version: %r" % data.get("version"))
    if data.get("rom_sha256") != rom_sha256(rom_bytes):
        raise ValueError("ROM mismatch for snapshot")
    machine.cpu.set_state(data["state"])
    return True
