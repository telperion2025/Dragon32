# Dragon 32

From-scratch emulator of the Dragon 32 (Dragon Data Ltd, 1982): MC6809E @ 0.894886 MHz, MC6883 SAM, MC6847 VDG, two MC6821 PIAs, 32 KB DRAM, 16 KB ROM. Python-first, macOS/Linux.

**Architecture note:** the CPU core is our own `m6809/` (ported from the SuperPET Rung E core in Commodore_PET) and the machine layer is our own `dragon/` package. The vendored `dragon32/`, `MC6809/`, `dragonlib/` trees are **DragonPy 0.9.3 by Jens Diemer (GPL v3)**, kept temporarily as a behavioural oracle only (see VENDORED-NOTICE.md + LICENSE.GPLv3); they are scheduled for removal once our machine layer reaches parity.

Entry in the Pre-1990 Emulation Campaign. House conventions: spec before code, [C]/[S]/[TBD] confidence marks, headless-testable stdlib core.

Design spec: docs/dragon32/design-spec.md

## Status

- [x] Design spec (S0 curation next)
- [ ] S0 curation (ROM + port tables + resource collection committed; keyboard matrix, cassette grammar, 6809 test corpus still open)
- [x] S1 MC6809E core — **from-scratch m6809/ core, ported from the SuperPET Rung E core (Commodore_PET pet6809); 85 unit tests; DragonPy's MC6809 demoted to behavioural oracle, no longer the engine**
- [x] S2 bus + SAM + ROM boot — **own dragon/ machine layer: boots the real ROM to "(C) 1982 DRAGON DATA LTD ... OK" (dragon/tests/test_boot.py)**
- [x] S3 video + keyboard (headless text; PRINT 9 end-to-end through the real matrix)
- [x] S4 cassette (CSAVE/CLOAD/LIST round-trip; .cas/.wav; loader added; bit-accurate FSK deferred)
- [x] S5 peripherals (snapshots, printer auto-capture, DAC, joystick)
- [~] S6 cartridges (mounting + Dragon 64 basic config + ACIA integrated; banking deferred)
- [x] S7 conformance (headless tests + Tkinter frontend + XRoar trace match verified (500 PCs))

## ROM policy

ROM and cassette/disk images committed to this repo are used purely for development (boot, regression and acceptance testing) and are presumed to be abandonware. Rights-holders who object may open an issue and the image will be removed promptly.

## Licence

Andrew Christison's own work, in `m6809/`, `dragon/`, `ui/`, `tools/` and `docs/`, is Copyright (c) 2026 Andrew Christison, under the MIT licence: see [LICENSE](LICENSE).

`dragon32/`, `MC6809/`, `dragonlib/` and some of `tests/` are a copy of DragonPy by Jens Diemer and others, under the GNU GPL, version 3 or later: see [VENDORED-NOTICE.md](VENDORED-NOTICE.md) and [LICENSE.GPLv3](LICENSE.GPLv3). The Dragon ROM, the BASIC source in `resources/dragon64-basic-src/`, and the games and manual in `resources/` belong to their owners and are under neither licence.
