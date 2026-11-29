# Dragon 32 — Port and Hardware Reference Tables

Reference data for the emulator, with house confidence marks: **[C]** confirmed against a cited source, **[S]** strong supposition, **[TBD]** open. Primary printed source for the PIA/SAM/VDG wiring: Darren Atkinson / 6809.org.uk "Dragon hardware details" (updated 2013-03-15), cross-checked against the Color Computer Technical Reference where the Dragon shares CoCo architecture.

## Memory map [C]

| Range | Contents |
|---|---|
| $0000-$7FFF | 32 KB DRAM (VDG screen window inside RAM, base via SAM display-offset bits) |
| $8000-$BFFF | 16 KB ROM (Dragon 32 v1.0) |
| $C000-$FEFF | Cartridge space / unmapped (open-bus law [TBD]) |
| $FF00-$FF1F | I/O block (PIA0 $FF00-$FF03, PIA1 $FF20-$FF23; gaps [TBD]) |
| $FFC0-$FFDF | SAM registers (write-only bit-pairs) |
| $FFE0-$FFFF | Vector region: reads the ROM MIRROR in both map types [C, verified by ROM boot: $FFFE/$FFFF reads ROM $BFFE/$BFFF = reset $B3B4; IRQ $FFF8 = $010C, FIRQ $BFFA = $0106, NMI $BFFC = $0109 (RAM stubs the ROM fills at boot)] |

**Unexpanded-D32 ROM/RAM alias law [C, 6809.org.uk]:** in SAM map type 1, writes to the upper 32K select ROM and RAM simultaneously, so the ROM byte at that address appears on the bus while RAM is write-selected — net effect: ROM data is copied into RAM by such a write.

## Clock and video timing

- Crystal 14.31818 MHz into the SAM [C]; SAM divides it: VCLK 3.579545 MHz to the VDG, CPU E clock = 0.894886 MHz (÷4) [C]. (Some Dragon 64s use a 14.218 MHz crystal instead [C, 6809.org.uk]; D32s run the NTSC-derived rate.)
- Frame model: NTSC VDG, 262-line, near-60 Hz [C]. PAL Dragon 32s pad the frame with a slightly different method than the D64's two clock-pauses, and horizontal sync pulses appear to be generated for the whole frame [C, 6809.org.uk]; PAL refinement is [TBD] and not needed for headless boot acceptance.
- VDG data lines: !A/S wired to D7, INV to D6, so text-mode bytes carry semigraphics/reverse bits inline [C].

## SAM (MC6883 / SN74LS783) registers at $FFC0-$FFDF [C, datasheet law]

Write-only, one register bit per bit-pair (even addr = clear, odd addr = set), selected by address:

| Addr | Register | Function |
|---|---|---|
| $FFC0-$FFC5 | V0-V2 | VDG mode mirror bits |
| $FFC6-$FFD3 | F0-F6 | Display offset (screen base = F x $0200) |
| $FFD4/$FFD5 | P bit | Page bit (D64 upper-32K mapping; unused on D32) |
| $FFD6-$FFD9 | S0/S1 | MPU rate (interleaved / fast) |
| $FFDA-$FFDD | R0/R1 | RAM size |
| $FFDE/$FFDF | TY bit | Memory map type 0 / 1 |

(The 2026-11-28 first draft of this table had the register groups wrong; corrected against the SAM datasheet law and the working decode, then verified by ROM boot: the boot sets F1 -> screen base $0400 and leaves map type 0 until after the RAM test.)

## PIA0 (MC6821) at $FF00-$FF03 [C, 6809.org.uk]

| Pin | Direction | Function |
|---|---|---|
| PA0-PA6 | in | Keyboard rows (7 rows). PA0 = right joystick fire, PA1 = left fire (pressing grounds the line) |
| PA7 | in | Comparator output: DAC voltage (from PIA1) vs selected joystick axis → the pot-read mechanism |
| PB0-PB7 | out | Keyboard columns (8) AND printer data lines via 74LS244 driver |
| CA1 | in | !HS from VDG → IRQ (edge selectable) |
| CB1 | in | !FS from VDG → IRQ (edge selectable) |
| CA2/CB2 | out | Analogue multiplexer select bits (S0/S1) |

## PIA1 (MC6821) at $FF20-$FF23 [C, 6809.org.uk]

| Pin | Direction | Function |
|---|---|---|
| PA0 | in | Cassette data in (single bit) |
| PA1 | in/out | Parallel port STROBE |
| PA2-PA7 | out | 6-bit DAC (audio, and joystick compare reference) |
| PB0 | in | Parallel port !BUSY |
| PB1 | out | 1-bit sound source |
| PB2 | out | ROM select on D64; D32 ROM reads it and configures SAM for 16K RAM if tied high |
| PB3-PB7 | out | VDG: CSS, GM0, GM1, GM2, !A/G |
| CA1 | in | Parallel port ACK → FIRQ |
| CB1 | in | Cartridge detection → FIRQ |
| CA2 | out | Cassette motor control |
| CB2 | out | Analogue mux side-Y enable (audio routing) |

**Sound routing [C]:** DAC output, cassette input and cartridge FSND go through an MC14529 dual 4-way analogue mux, selected by PIA0 CA2/CB2; mux output shares the sound bus with the PB1 1-bit source (output-high vs low on PB1 shifts the mix voltage — see the 6809.org.uk measurement table if fidelity of analogue mixing ever matters).

## Dragon-specific quirks [C, 6809.org.uk]

1. **Semigraphics-6 colour limit:** the colour-select bit shares D7 with !A/S (semigraphics enable), so SG6 shows only two colours + black, in two selectable colour sets (not the VDG's four).
2. **No external character generator:** in SG6 the "text" pattern is a vertically repeating bit pattern of the data bus, bit 6 visually always off.
3. **Centronics parallel printer port** on PIA0 PB / PIA1 PA1/PB0 — not present on the CoCo.
4. **SAM/VDG mismatch modes:** configuring VDG semigraphics-4 with a larger SAM mode yields extra high-resolution semigraphics modes (datasheet-documented; emulator should decode via SAM mode, per the datasheet).

## ROM

- Dragon 32 v1.0, 16 KB, sign-on block at offset 0x3494: "DRAGON DATA LTD . 16K BASIC INTERPRETER 1.0 / (C) 1982 BY MICROSOFT" [C, in-repo dump].
- Verified dump in repo: `roms/d32.rom.b64` (base64; decode to 16384 bytes), **md5 3420b96031078a4ef408cad7bf21a33f** [C, verified]. Provenance: Abdess/retrobios GitHub mirror of the Steve Evans "Zephyr" raw dumps uploaded to The Dragon Archive (26 Nov 2012) — the same d32.rom XRoar's documentation uses for `-machine dragon32`.

## Open items feeding S0/S2/S3 [TBD]

1. Keyboard row→column character matrix (7 rows × 8 columns; recover empirically from the ROM scanner as with the Ace/TRS-80, plus Dragon service-manual schematic).
2. Cassette block grammar byte-level confirmation (believed CoCo 1500-baud: 1200 Hz "0" / 2400 Hz "1", 8-N-1, $55 leader, $3C sync).
3. Open-bus / unmapped-read values (cartridge gaps, $FFE0+).
4. SAM video-contention penalty (start flat, refine per XRoar traces).
5. Exact interrupt priorities as used by the ROM (IRQ vs FIRQ, CA1/CB1 edges).
