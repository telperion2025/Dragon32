# S4 cassette: findings and open bug (2026-11-29 session)

## Tape-write law, extracted empirically from the ROM [C]

- **Output path**: the ROM writes a stepped sine to the 6-bit DAC on
  PIA1 A ($FF20, values in PA2-7, upper 5 bits used).  One sine cycle =
  **36 samples from the table at $BE44-$BE67** (upper-5-bit sine: 80 90
  a8 b8 ... 00 00 00 ...), written **~19 CPU cycles apart**; measured
  carrier ~1268 Hz on our flat cycle model (intended ~1200 Hz; the 5%
  gap is the missing video-cycle-stealing, same flat-timing [TBD] as the
  TRS-80 +6 T decision).
- **Routines** (from the ROM's own vector table at $8015-$8029):
  - $801B -> $BE68 write leader; $801E -> $BE12 output byte in A;
    $8021 -> $BDE7 init read; $8024 -> $BDAD input byte;
    $8027 -> $BDA5 get one bit into CC.C.
  - Leader routine $BE68: PSHS, LBSR $BDCF (relay on: ORA #$08 to $FF21,
    CA2 motor), then LDX $90 (leader byte count, **D32 = 128**) and 128
    calls to the byte writer with A=$55; PULS, RTS.
- **Byte container law** [C, format198x crate docs + our RAM dump]:
  blocks = `0x55... leader, 0x3C sync, type, length, payload, checksum`
  (wrapping sum of type+length+payload); filename block = type 0x00,
  15-byte header; data block type 0x01; EOF block type 0xFF; buffer at
  $01DA; BLKTYP/DBLEN/DBADR at $7C/$7D/$7E-$7F.
- **Bit encoding**: inside $BE12 the data byte is pushed on S, B walks a
  1,2,4,...$80 bit mask (ASLB), BITB ,S selects the bit; the 0-path and
  1-path advance the sine-table pointer by ,X+ vs ,X++ (a skipped sample
  = a phase jump — consistent with the "bit phase flag" at $84 and the
  pulse-width counter at $82 on the read side).  Exact phase/width
  grammar still to be settled by dynamic trace [open].
- **Keyboard**: SHIFT+2 = `"` verified against the ROM echo; type_line
  now supports {...} shifted groups.

## Closed bug: CSAVE never returns (FIXED 2026-11-29)

**Root cause: BITA/BITB in the m6809 core wrote the result back into the
accumulator.**  BIT is flags-only on the 6809 (like CMP).  In the byte
writer $BE12, `BITB ,S` (postbyte E4, RR=11 -> S per the DragonPy
law) ANDed the bit mask B with each pushed data byte — the filename
block is mostly `$00`, so the mask collapsed to zero on the first test
and ASLB then never produced the terminating carry: infinite leader.

Fix: the ALU dispatch in m6809/core.py now treats low=0x5 (BIT) like
low=0x1 (CMP), flags-only, register unchanged.  Regression tests:
m6809/tests/test_m6809_core.py `TestBitFlagsOnly` (BITA/BITB imm and
indexed; Z/V/N law).  Verified: `CSAVE {2}T{2}` now returns to OK —
the writer exits after 79,407 steps to the block driver at $B994,
screen shows `CSAVE "T"` / `OK` (tools/trace_csave.py).

Decode lessons recorded:
- The static "disassembly" that blamed CMPX was wrong twice over:
  the sine pointer is **Y**, not X (`LDY #$BE44` = 10 8E; `CMPY #$BE68`
  = 10 8C), and postbyte A0 = ,Y+ not ,X+.  Decode discipline upheld:
  the core's own postbyte grammar (bit7 complex-mode flag, RR 00=X
  01=Y 10=U 11=S, mode 4 = ,R, mode 0/1 = ,R+/,R++) matched DragonPy's
  INDEX_POSTBYTE2STR exactly [C].
- ASLB was suspected from a bad isolation harness (print-before-step
  ordering); re-run clean, it was correct.

## S4 round trip ACHIEVED (2026-11-29, second session)

**CSAVE -> DAC capture -> cassette input -> CLOAD -> LIST shows
"10 PRINT 9"**, all through the ROM's own routines.  dragon/cassette.py
(TapeOut / decode / parse_blocks / TapeIn), tests in
dragon/tests/test_cassette.py, demo in tools/cload_roundtrip.py.

### Complete tape law [C, empirical, byte-verified]

- **Write**: stepped sine to the 6-bit DAC on PIA1 A ($FF20).  Each bit
  = ONE 36-sample sine cycle from $BE44-$BE67: bit 0 = 36 single-step
  walks (~19T/write, ~684T), bit 1 = 18 double-step walks ,Y++
  (~23T/write, ~414T).  Bits LSB-FIRST (mask walks 1,2,4...$80).
- **Container**: leader $55 x128 (+1 observed), sync $3C, then
  LSB-first bytes: type, length, payload..., checksum (wrapping sum of
  type+length+payload).  Filename block type $00 (15-byte header,
  name space-padded, buffer $01DA); data block type $01; after the
  last data block: 2-byte $55 mini-leader + $3C + EOF block $FF/$00/
  checksum $FF.  Each block gets its own leader+sync.
  Verified: "T" filename block and the tokenized program block
  (image at $1E01, `10 PRINT 9` = 1E 09 00 0A 87 20 39 00 00 00)
  decode checksum-exact and byte-identical to RAM.
- **Read** ($BDA5 via $BD91/$BD8A): polls $FF20, RORB moves bit 0
  (cassette input level) into carry; a loop {INC $82; LDB $FF20; RORB}
  counts passes = half-cycle width into $82; the bit is the CMPB $92
  carry law (narrow half-cycle = 1).  Bytes assemble LSB-first
  (RORA, DEC $83 loop at $BDB1).  $84 = phase flag (which half-cycle
  comes first); $93/$94 = synchroniser width thresholds.  Motor =
  CA2, bit 3 of $FF21 ($BDCF ORA #$08 on, $BDDD ANDA #$F7 off).
  The reader measures durations, so playback phase offset is
  harmless; our flat-timing width counts (~13 passes for a 0-half,
  ~8 for a 1-half) land correctly against the $92/$93/$94 thresholds
  [flat-timing caveat: real iron has video cycle-stealing, TBD].
- TapeIn anchors playback at the ROM's own motor-on ($FF21 bit 3)
  and thresholds the DAC stream at 128 for the input level.

## Next rung (S4 exit)

1. ~~Fix the $BE12 loop~~ DONE (BIT flags-only fix).
2. ~~CSAVE -> capture -> CLOAD -> LIST round trip~~ DONE (above).
3. Mount Sorcerer .cas (resources/Cassette_games/) through the real
   read path (convert .cas chunked-CAS blocks -> DAC level timeline).
3. Wire cassette IN: PIA1 A read returns bit0 = tape input level
   (threshold the recorded DAC stream at 128).

## Session update: .cas mount through ROM synthesis [C]

### The TapeIn gap-cut bug
TapeIn originally cut the event list at the largest inter-event gap,
assuming it separated setup noise from the tape.  In reality the
pause between CSAVE's filename block and its data block is larger
than any setup noise, so the cut silently deleted the filename
block and every load failed with `?IO ERROR`.  The cut is gone:
extra leading events are just level-0 silence, which the reader
skips harmlessly.  (This bug masked the true cause of every
"synthesized waveform" failure: the raw capture only passed because
its 14.7M-cycle boot gap outranked the mid-tape gap.)

### ROM-driven synthesis (blocks_to_events_via_rom)
Hand-rolled level timelines fail because the writer's waveform has
per-byte boundary stretches and motor spin-up phase the reader's
synchroniser is tuned to.  Instead, arbitrary `(type, payload)`
blocks are encoded by DRIVING THE ROM'S OWN WRITER on a live
machine: poke payload at $6000, $7C=type/$7D=len, $7E/$7F=DBADR
(BIG-ENDIAN: $7E=high, verified against real CSAVE state 01 DA),
sentinel-JSR the leader vector ($801B) then the block body ($B999),
capture the DAC stream anchored at motor-on.  Returns compact
parallel arrays (int64 times + byte values) so whole-game tapes fit:
the 123-chunk Sorcerer tape is 7.3M events / 62 MB.

- **A leader before EVERY block, including EOF.** The ROM's CLOADM
  re-enters read-init ($BDE7: motor-on + spin-up delay) before each
  block, so the reader needs a fresh leader to resync at every block
  boundary.  A CSAVE-captured tape gets away with a 2-byte mini-leader
  before EOF only because CLOAD's loop does not re-init between blocks.
- Verified byte-identical: decode(synthesis) == input blocks, and the
  synthesized CSAVE "T" tape CLOADs through the ROM reader.

### CLOADM flow law [C, from execution traces]
- CSAVE "T" captures: leader(129) filename-block leader(130) data-block
  mini-leader(2) EOF-block.  CLOAD round trip through the ROM reader.
- `CLOADM "name"`: BASIC reads the filename block ($01DA buffer),
  name match, copies header[13:15] -> DBADR (load address), then the
  load loop `$B75A`: JSR [$8021] (motor+leader search), JSR $B93E
  (one block: ORCC #$50, break-check $B925, LDX $7E, sync search
  $3C, type-> $7C, len-> $7D, payload stored at ,X with read-back
  compare, checksum) until `TST $7C; BPL` fails (bit 7 set = EOF
  block), then motor-off and the statement handler EXECs the loaded
  code (ROM at $B5C6: JSR $0182 into RAM).
- Filename search skip loop `$B719`: read blocks while type < $80.
- The data-block exit test at $B917 runs only when the motor-off ANDA
  leaves Z; the load loop's real exit is the BPL on $7C bit 7.
- Machine-language loader files: header type $02, load address from
  the 15-byte filename header; the loader is EXECed on completion.

### Sorcerer Of Claymorgue Castle (1983) .cas: MOUNTED [C]
- .cas parses with our own parse_blocks: 123 chunks, checksums valid.
  File 1 = loader "ADVENT": chunks $00/$01/$FF (255-byte M/L loader,
  header load address $017F); then 120 game-data chunks of type $87.
- Full 123-chunk synthesis (62 s) and playback: `CLOADM "ADVENT"`
  loads and EXECs the loader, which prints the Scott Adams title
  screen ("ADVENTURE INTERNATIONAL PRESENTS / #13: CLAYMORGUE
  CASTLE", "NOW LOADING") and reads its $87 chunks THROUGH THE ROM
  READER (the loader JSRs $BD8A itself).
- Whole-game load: see tools/ section below.
