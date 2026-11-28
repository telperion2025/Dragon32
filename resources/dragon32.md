# Dragon 32 — Curated Source Collection

Reference-only list for the emulator project. Links are pointers, not mirrored content (except the ROM, committed under the house ROM policy).

## Hardware references

- **Darren Atkinson, "Dragon hardware details"** — https://www.6809.org.uk/dragon/hardware.shtml — the best single page: SAM alias law, PIA0/PIA1 full pin assignments, PAL padding, SG6 colour restriction, analogue mux and sound-bus measurements. Basis of `docs/dragon32/port-tables.md`.
- 6809.org.uk Dragon index — https://www.6809.org.uk/dragon/ — further SAM-VDG interaction notes and the XRoar home page (http://www.6809.org.uk/dragon/xroar.shtml).
- Color Computer Technical Reference (Tandy) — for the shared SAM/6847/6821 architecture; available as scans on archive.org (search "Color Computer Technical Reference Manual").
- Motorola datasheets (multiple mirrors): MC6809E, MC6883/74LS783 SAM, MC6847 VDG, MC6821 PIA.

## ROM

- **In-repo dump:** `roms/d32.rom.b64` (base64 of the 16384-byte ROM), md5 3420b96031078a4ef408cad7bf21a33f, Dragon 32 v1.0 ("DRAGON DATA LTD / 16K BASIC INTERPRETER 1.0 / (C) 1982 BY MICROSOFT").
- Provenance chain: Steve Evans (Zephyr) raw dumps uploaded to The Dragon Archive 2012-11-26 (http://archive.worldofdragon.org/phpBB3/viewtopic.php?f=5&t=52), mirrored at https://github.com/Abdess/retrobios/blob/main/bios/Dragon/Dragon/d32.rom and distributed via Color Computer Archive's XRoar ROM set (https://colorcomputerarchive.com/repo/ROMs/XRoar/Readme.txt).
- XRoar usage: `xroar -machine dragon32 -extbas d32.rom` (the ROM image doubles as the boot ROM; the "extbas" naming is an XRoar convention).

## Emulator oracles

- **XRoar** (Ciaran Anscomb) — the reference Dragon/CoCo emulator, our trs80gp-equivalent for trace and behaviour cross-checks. Source: https://www.6809.org.uk/xroar/ (development on 6809.org.uk / GitLab mirror).
- MAME (`dragon32` machine) — secondary oracle for SAM/VDG micro-behaviour; source modules: mamedev/mame `src/mame/drivers/dragon.cpp`, `src/devices/video/mc6847.cpp`, `src/devices/machine/mc6821*`.

## Cassette and software sources (for S4 acceptance)

- The Dragon Archive — http://archive.worldofdragon.org/ — the primary software archive (.cas and .dsk images; site was unreachable from our sandbox on 2026-11-28, retry from Zeus if needed).
- Internet Archive "Dragon 32/64" software collections — https://archive.org/details/... (search "Dragon 32 collection"; TOSEC-style sets include .cas files).
- Color Computer Archive — https://colorcomputerarchive.com/ — CoCo-side tapes; the Dragon cassette format is believed identical [S].
- CAS container law (CoCo/Dragon): bit-packed FSK, 1200 Hz "0" / 2400 Hz "1", 8-N-1 per byte, $55 leader; Dragon block grammar to be confirmed in S4 (see port-tables.md TBD #2).

## 6809 core references

- MC6809 programming manual + datasheet timing (E/Q clock phases, 6809E external-clock semantics).
- Golden-core candidates for the S1 lockstep difftest [TBD]: MAME `m6809` core (mamedev/mame `src/devices/cpu/m6809/`), XRoar's own 6809 core, or the public "6809 function test" ROM suites circulating in the CoCo community.
