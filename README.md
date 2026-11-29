# Dragon 32

From-scratch emulator of the Dragon 32 (Dragon Data Ltd, 1982): MC6809E @ 0.894886 MHz, MC6883 SAM, MC6847 VDG, two MC6821 PIAs, 32 KB DRAM, 16 KB ROM. Python-first, macOS/Linux, own emulator not a wrapper.

Entry in the Pre-1990 Emulation Campaign. House conventions: spec before code, [C]/[S]/[TBD] confidence marks, headless-testable stdlib core.

Design spec: docs/dragon32/design-spec.md

## Status

- [x] Design spec (S0 curation next)
- [ ] S0 curation (ROM + port tables + resource collection committed; keyboard matrix, cassette grammar, 6809 test corpus still open)
- [x] S1 MC6809E core
- [x] S2 bus + SAM + ROM boot
- [x] S3 video + keyboard (headless text)
- [~] S4 cassette (media layer .cas/.wav + write capture; ROM-driven CLOAD not yet working)
- [~] S5 DAC / joysticks / printer / snapshots (snapshots implemented)
- [~] S6 cartridges (mounting implemented; D64 optional not done)
- [~] S7 conformance (headless tests + Tkinter frontend; XRoar installed for traces)

## ROM policy

ROM and cassette/disk images committed to this repo are used purely for development (boot, regression and acceptance testing) and are presumed to be abandonware. Rights-holders who object may open an issue and the image will be removed promptly.
