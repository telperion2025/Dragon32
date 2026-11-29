# Dragon 64 BASIC source listing (vendored reference)

Provenance: github.com/davidlinsley/DragonBasic (fetched 2026-11-29).
The recovered source of the Microsoft 16K BASIC interpreter for the
Dragon 64 (BASIC-69), OCR'd and corrected from the 1983 paper
assembler listing produced at Dragon Data's R&D facility, Port
Talbot.  Builds with lwtools are byte-identical to the original ROM
images (per upstream; our d64_1.rom/d64_2.rom match these hashes).

Hosting permission: see LICENSE.md — granted by Microsoft, with
Dragon Data IP release from Eurohard SA, for historical archival /
reference / interest purposes.

Vendored here as REFERENCE ONLY (the D64 banking/entry laws,
ACIA addresses, PIA init law — see docs/dragon32/s6-cartridge-notes.md).
Not imported by any dragon/ code.

Files: the 13 corrected assembler sources (src/ upstream).  The
upstream repo also has scans/ (340 listing pages), ocr/ (per-page
OCR) and a RASM09 assembler manual PDF — not vendored here.
