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

## Open bug: CSAVE never returns

After the leader, the byte writer $BE12 enters a loop from which it does
not return: 200,000 consecutive steps with PC never outside $BE00-$BE80,
sine samples written continuously (58 KB worth in a 700-frame capture vs
the ~800 bytes a 2-line program should produce).  The block-writing
driver is therefore never reached a second time and CSAVE never returns
to OK.

Suspects, in order:
1. a branch/flag semantics bug in the core for CMPX #imm16 + BCC / the
   ,X+ vs ,X++ indexed paths as used by $BE23-$BE33 (static decode of
   this loop is self-contradictory — decode discipline: verify against
   the core's own tables, never mental bit-slicing);
2. the sine-table wrap condition depending on a bus read (what does the
   real machine return for LDA ,X+ past $BE68?);
3. our PIA model's read-back of $FF20 bits (the writer never reads, so
   unlikely).

Repro: boot, type `10 PRINT 9\r`, `CSAVE {2}T{2}\r`, run 300 frames,
profile PCs — all inside $BE00-$BE80, $7C-$7F never advance past the
filename block values (0x00, 0x0F, $01DA).

## Next rung (S4 exit)

1. Fix the $BE12 loop (dynamic single-step trace from byte start until
   the non-returning branch; compare against the DragonPy oracle core
   instruction-for-instruction on the same stream — the oracle's
   CSAVE completes).
2. Decode the bit law precisely, then: CSAVE -> capture -> CLOAD -> LIST
   round trip through the ROM's own routines (mount Sorcerer .cas after).
3. Wire cassette IN: PIA1 A read returns bit0 = tape input level
   (threshold the recorded DAC stream at 128).
