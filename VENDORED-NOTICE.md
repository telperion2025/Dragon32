# Vendored third-party code notice

The following trees in this repository are **vendored third-party code**,
not written by us. They are kept **temporarily, as a behavioural oracle
only** — no code in `m6809/` or `dragon/` (our own emulator) imports them,
and they are scheduled for removal once our machine layer reaches parity.

## Vendored trees

- `dragon32/`, `MC6809/`, `dragonlib/`, and the vendored files under
  `tests/` (`test_base.py`, `test_BASIC_Dragon32.py`, `test_BASIC_simple09.py`,
  `utils.py`, `project_setup.py`) and `dragon32/tests/`

## Origin and licence

- Project: **DragonPy** — "Dragon 32 emulator in Python"
- Author: **Jens Diemer <git@jensdiemer.de>** and the DragonPy team, see
  the `:copyleft:` / "AUTHORS" references in the file headers; based on
  ApplePy by James Tauber (MIT, per the periphery_dragon.py header).
- Upstream: https://github.com/jedie/dragonpy (the repository is currently
  unavailable/deleted upstream; vendored copy obtained from that
  repository while it was public, DragonPy version 0.9.3).
- Licence: **GNU GPL v3 or above** (`LICENSE.GPLv3` in this directory).
  Copyright and licence headers in the individual files are preserved
  unchanged.

Until the vendored trees are removed, the GPLv3 applies to them. Our own
emulator code (`m6809/`, `dragon/`, `docs/`, `tools/`, `ui/`) is written
from scratch and is not a derivative work of DragonPy.
