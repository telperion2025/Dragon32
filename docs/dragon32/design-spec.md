
# Dragon 32 Emulator — Design Specification

Repo: `telperion2025/Dragon32` (empty at drafting; this spec is its first commit, at `docs/dragon32/design-spec.md`).
Campaign context: entry in the Pre-1990 Emulation Campaign (micros wave). House conventions apply: spec before code, **[C]** confirmed / **[S]** strong-supposition / **[TBD]** open items, Python-first with the performance ladder (Python → Numba/Cython hot core → Go), macOS/Linux targets, our own emulator not a wrapper, stdlib-only core + headless conformance mode + GUI frontend (Tkinter per the TRS-80/Ace pattern).

## 1. Machine identification

The Dragon 32 (Dragon Data Ltd, Port Talbot, Wales, 1982): a Tandy Color Computer-derived home micro, NTSC-clock-derived, PAL-output, 32 KB RAM, 16 KB ROM containing a Microsoft-derived BASIC ("Extended Color BASIC" lineage). A Dragon 64 differs mainly in 64 KB RAM, dual 16 KB ROMs (second bank switched at $8000? bank law [TBD]) and a 6850 ACIA for serial — but **the D32 is the emulation target**; D64 is a later extension stage.

## 2. Hardware inventory and confidence marks

- **CPU: Motorola MC6809E** at **0.894886 MHz** (3.579545 MHz NTSC colourburst ÷ 4); the "E" variant is clock-synchronous to the SAM, not self-timed — bus timing is driven externally, which matters for the scheduler model. [C] (Dragon 64 PAL units clock at 0.888625 MHz from PAL-derived timing; we emulate the D32 rate.)
- **SAM: MC6883 / SN74LS783 Synchronous Address Multiplexer.** Memory-map steering, DRAM refresh, VDG memory-cycle interleave, display offset register, and clock-rate bit. Register block at **$FFC0-$FFDF** (write-only bit-pairs: TY, S, F, V, M0, M1, R0, R1). [C] for the block; exact per-register bit law copied from the SAM datasheet in S0.
- **VDG: MC6847** (NTSC) with PAL conversion circuitry (the Dragon inserts ~50 extra scanlines per field, via two clock-pauses after FS — 625-line near-PAL output from a near-NTSC VDG). [C]
- **PIAs: two MC6821.** PIA0 at **$FF00-$FF03** (control/data A/B): VDG mode/control lines, cassette motor + data, joystick comparators. PIA1 at **$FF20-$FF23**: keyboard rows/columns, printer parallel port (Centronics via latch — a Dragon-specific addition over the CoCo), 6-bit sound DAC. [C] for addresses; per-bit assignments a S0 port-table deliverable.
- **Sound: 6-bit DAC** on PIA1 port B bits 0-5 ($FF23), ~1-bit/tone use by ROM `SOUND` statement; no PSG. [S]
- **Cassette: 1500 baud "Color BASIC format"** FSK (1200 Hz "0" / 2400 Hz "1", 8-N-1 serial bytes, leader of 128+ bytes $55, $3C sync, block structure with filename + 255 leader between blocks), CSAVE/CLOAD/CLOADM/AUTO-start headers. [S] — believed identical to the CoCo ROM format; to be confirmed byte-exactly against a real ROM capture in S4.
- **Keyboard: 8×8 matrix** (53-key UK layout) scanned via PIA1, plus SHIFT/CTRL/ENTER/BREAK rows. [S] — exact matrix to be recovered empirically from the ROM scanner (the method that worked for the Ace/TRS-80) and/or Dragon schematics in S0.
- **Cartridge port** at $C000-$FFDF (8 KB map, CART line to PIA0 CA1), **joystick comparators** (2× DAC pot scan via SAM VDG-clear timing — [TBD] exact law), **Dragon parallel printer** at the PIA1 latch. Cartridge = stage S6; printer = S5.
- **Memory map** [C]:
  - $0000-$7FFF 32 KB DRAM (also the VDG screen window, base set by SAM display-offset bits)
  - $8000-$BFFF 16 KB ROM
  - $C000-$FEFF cartridge / unmapped (open-bus law [TBD], likely floating last-value)
  - $FF00-$FF1F I/O (PIA0 $FF00, PIA1 $FF20; unused slots [TBD])
  - $FFC0-$FFDF SAM registers
  - $FFE0-$FFFF vector region reads the ROM mirror in both map types [C, verified by ROM boot; reset $B3B4, IRQ $010C / FIRQ $0106 / NMI $0109 are RAM stubs filled by the ROM]

## 3. CPU core: from-scratch MC6809E

The fleet's first 6809. Table-driven decode like the TRS-80 Z80 core: page-1 ($10) and page-2 ($11) prefixes, TST/CLRV/etc. two-byte ops, inherent/IMM/DIR/EXT/IDX/INDX indexed modes (5-bit offset, 8/16-bit offsets, auto-increment/decrement, indirect via []), EXG/TFR register pair table, PSHS/PULS/PUSH/PULU with system byte (CCR masking and the PSHS A,B,DP,X,Y,CC full push), indexed-addressing `B`/`A` offsets, the full CCR with **E/F/H/I/N/Z/V** flags (V and H semantics on DAA/ADC/SBC being classic bug sources — mirror the DAA lesson from the Z80 project), MUL, DEC/INC on memory, SWI/SWI2/SWI3/FIRQ/IRQ/NMI vector priorities, `CWAI` and `SYNC`, and the E-clock bus-cycle timing model (6809E: address valid on Q high, data on E low; cycle counts in "cycles minus one" from the datasheet).
Conformance: **golden-core lockstep difftest** (the reusable Ace method) against a golden 6809 (candidate refs [TBD]: MAME `m6809`, `xroar` core, or a Python golden core), plus the public 6809 instruction test ROMs if a good set exists ([TBD] in S0). Timing oracle: XRoar trace comparison, the same role trs80gp plays for the TRS-80 machines.

## 4. Scheduler and timing model

Bus-slot scheduler (QL/Z80 house pattern): a T-state ledger per frame. **NTSC frame = 262 lines × 228 cycles = 59,736 T at 0.894886 MHz ≈ 60 Hz** [S — to verify against SAM datasheet; PAL Dragons run near-50 Hz output but keep the NTSC CPU clock on D32s]. The SAM's interleave (VDG fetch cycles stealing from CPU refresh slots) is modelled as a coarse per-access video-contention factor [TBD exact penalty; start flat like the Model III +6 T decision, refine only if a conformance test cares]. NMI/IRQ delivered from PIA control lines via edge detection at instruction boundaries; FIRQ honors the E-flag save rule.

## 5. Video model

Framebuffer-first: 6847 mode decode from the SAM-screen window into a host raster (256×192 text modes region + border), 9 display modes (text 32×16, semigraphics-4/8/12/24, graphics 64×64/128×64/128×96/128×192/256×192, colour-set semantics, CSS/INV/AS bits, artifact colours on the high-res modes [TBD]). Dragon-specific: **semigraphics-6 colour restriction** (two colours + black, two sets) because the colour-select bit shares a data line with the semigraphics-enable bit [C], and the PAL 624-line timing insertion. Char ROM: MC6847 character generator, public-domain redraw acceptable (5×7 glyphs, bitmap from the datasheet is low-risk [S]).

## 6. Software interfaces (S0 curation ledger)

- **ROM**: Dragon 32 v1.0 (16 KB, "DRAGON" sign-on + "© 1982 by Dragon Data Ltd" + Microsoft-derived BASIC READY). Per the 2026-11-28 house ROM policy, ROMs may be committed in-repo (presumed abandonware, NOTICE section, removal on request) once sourced and md5-verified; candidate sources: archive.org Dragon ROM dumps, the XRoar/EMU2K reference lists [TBD md5].
- **Cassette container**: `.cas` (CoCo/Dragon CAS format = bit-packed 1200/2400 Hz pulses, leader bytes, one byte per .cas byte with 8-N-1 framing) and `.wav` round-trip through the media layer, shared with the TRS-80 Stage-5 `cassette_media.py` design.
- **Cartridges**: `.rom` images at $C000, CART-line assert law.
- **Reference emulator/oracle**: XRoar (the standard Dragon emulator) for behaviour, trace and timing cross-checks; MAME for VDG/SAM micro-behaviour.
- **Curated sources**: `resources/dragon32.md` — SAM datasheet, MC6847 datasheet, Dragon schematics (Dragon Data service manual), 6809 datasheet, 6809.org.uk hardware pages, Dragon-Data Tano/Penfold archive links, CoCo Technical Reference (for the shared PIA/SAM architecture), all as reference-only links.

## 7. Stages

- **S0 — Curation and reference data**: close the hardware TBDs (PIA bit tables, keyboard matrix, cassette block grammar, ROM md5s, open-bus law, FIRQ/IRQ priorities in ROM use). Deliverables: `resources/dragon32.md`, `docs/dragon32/port-tables.md`.
- **S1 — MC6809E core**: table-driven core, unit test suite, golden-core lockstep harness. Exit: core passes the chosen 6809 test corpus at the functional level.
- **S2 — Bus, SAM, DRAM, ROM boot**: bus with full memory map, SAM register block, DRAM flat, real ROM boots to sign-on + READY (`10 PRINT 9` end-to-end test, the house shakedown).
- **S3 — VDG video + PIA keyboard**: framebuffer render, all 9 modes + Dragon semigraphics-6 restriction, host keymap onto the matrix; first screenshots. **Done**: all VDG modes decoded — graphics G1C-G6R, internal alpha, and (S7) ALPHA_EXT semigraphics-6 with the Dragon two-colour quirk, SG8/SG12/SG24 slice law, DMA bit law (dragon/vdg.py, docs/dragon32/s3-vdg-notes.md); byte laws [S]-grade until the live XRoar run.
- **S4 — Cassette**: FSK codec, CAS/WAV containers, ROM-driven CSAVE→CLOAD round-trip through the ROM's own routines (acceptance, Ace/Stage-4 style).
- **S5 — Peripherals**: 6-bit DAC sound, joystick comparators, Centronics printer port (file capture), state snapshots (versioned, ROM as SHA-256 digest, the QL/Ace snapshot pattern). **Done**: DAC capture + WAV synth, four-pot joystick via the traced mux/SAR law, printer byte capture (PRINT#-2 strobe law), versioned snapshots with ROM digest (docs/dragon32/s5-peripherals-notes.md); PB1 1-bit mixing [TBD S7].
- **S6 — Cartridge + Dragon 64 extension**: CART line, .rom mount, optional D64 (RAM at $8000 bank law [TBD], ACIA). **Done**: cartridge mount + DK autostart law ($B432 probe, jump to $C002), cart overrides the ROM mirror in $C000-$FFDF in both map types, CART → PIA1 CB1 → FIRQ rewiring, snapshot support (docs/dragon32/s6-cartridge-notes.md); **D64 done**: dual-ROM machine (rom2 param), PIA1 PB2 ROM-select law, `EXEC` → BOOT64 → 64K BASIC accepted on the real ROMs (ROM 2 copied to RAM $C000-$FEFF, 1983 Microsoft sign-on), the 64K-option map-1 law (SAM R1 set → $8000-$FFDF is real RAM in map 1; the 32K alias law only holds with the option off), minimal 6551 ACIA at $FF04-$FF07, snapshot rom2 digest (dragon/tests/test_d64.py). Full ACIA serial I/O [TBD S7].
- **S7 — Conformance and polish**: XRoar trace comparison, golden boot logs, Tkinter frontend (`python3 -m ui.tk_frontend`), Monitor window, full regression suites. **In progress**: conformance harness + golden boot lock done — portable `tools/compare_trace.py` (XRoar cross-check, SKIP without XRoar; traces OUR core, not DragonPy), `tools/trace_ours.py` per-instruction tracer, golden 100k-PC boot log (zlib+base64, md5-pinned) replayed by `dragon/tests/test_conformance.py` (docs/dragon32/s7-conformance-notes.md). **Frontend on OUR core done**: `python3 -m ui.tk_frontend` drives DragonMachine (`--d64` for the 64K machine), Monitor window with Pause/Step/Reset + hex peek; logic in tkinter-free `dragon/frontend.py`, 14 headless tests. SAM contention. **Full 6551 ACIA done**: `dragon/acia.py` (double-buffered TX law, RX + DTR handshake, b7 interrupt state polled not wired [S storm-law]), ROM acceptance `POKE 1023,1` + `PRINT#-2` through ZOUTHS, snapshot `acia` key. **PB1 1-bit mix done**: CB2 DAC-gate law (ROM drives $3F around each tone) + PB1 independent full-scale 1-bit source, mixed in `SoundOut.to_wav` [C gate/mux law, S level]. **VDG mode completion done**: ALPHA_EXT (SG6 with the Dragon two-colour quirk), SG8/SG12/SG24 (32-byte-row slice law, V=6 → SG24 added), DMA (256x192 1-bit) rendered and white-box tested (dragon/tests/test_vdg.py). **S7 fuzz hardening done**: 4 core fixes (illegal indexed postbyte decode, EXG/TFR undefined codes no-op, MUL C = bit 7 of product low byte, DAA third arm), full traced Dragon shift law in machine + frontend, random-opcode fuzz + reference fuzz clean. Remaining [TBD]: live XRoar match-length + GUI run (Andrew's Mac). SAM video-contention flat factor DONE [S]: frame budget 262×228/4 = 14934 e-cycles (e = T/4 interleave), FS edges now true 60 Hz; per-mode exactness deferred to the XRoar run.

## 8. Acceptance targets

1. Real ROM boots cold to the Dragon sign-on and BASIC **READY** prompt (headless screen-text assertion).
2. `PRINT 9` prints ` 9` back at READY (core correctness through the expression evaluator, the TRS-80 `?SN Error` lesson).
3. CSAVE→decode→CLOAD→LIST round-trip shows the saved line (both `.cas` and `.wav`).
4. A preserved Dragon game loads from cassette and runs (candidate: from the Dragon archive / TOSEC sets, chosen in S0).
5. XRoar bus-trace match on boot and a BASIC session, cycle-for-cycle within the flat-contention approximation.

## 9. Risks and lessons imported from the fleet

- **CCF/DAA/X-flag-class bugs**: the Z80 fleet's worst bugs were flags. The 6809's V/H/DAA/CWAI flag semantics get dedicated fuzz tests from day one; golden-core lockstep is the difftest of record.
- **16-bit store bug pattern**: `LD (nn),HL`-class bugs (TRS-80, Ace) — the 6809's 16-bit ops (`STX`, `LDD`, `EXG`, `PULS`) get bus-width assertions immediately.
- **Keyboard ghosting/holds**: change-detect ROM scanners need multi-frame scripted holds; script the key-hold law from the start (2-3 frames).
- **Pure Python speed**: 6809 at 0.89 MHz ≈ 15k e-cycles/frame is comfortable in Python (slower than the 3.25 MHz Ace, which was fine); Numba/Go only if S7 profiling says otherwise.
- **GUI on macOS Tk**: keysym-based key table, stale-release timers (the Ace hardening).

## 10. TBD ledger at spec time

1. PIA0/PIA1 per-bit port tables (data/control direction laws) — S0.
2. Keyboard matrix rows/columns exact assignment — S0 (empirical + schematic).
3. Cassette block grammar byte-level confirmation — S4.
4. Open-bus / unmapped-read values — S0/S2.
5. SAM video-contention penalty (flat factor first) — S7. **Done**: flat factor (e = T/4, 14934 e-cycles/frame); per-mode exactness vs XRoar.
6. Joystick comparator DAC timing law — S5.
7. ROM md5 set for D32 v1.0 — S0.
8. Golden-core / 6809 test corpus choice — S0/S1.
9. NTSC frame T-count exact (262×228) and VSYNC/FS/HS line law — S3.
10. Dragon 64 ROM bank-switch law — S6. **Done**: PB2 select + 64K-option map-1 law (see s6-cartridge-notes.md).
