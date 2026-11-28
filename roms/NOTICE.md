# ROM Notice

`d32.rom.b64` in this directory is the base64 encoding of the 16384-byte Dragon 32 v1.0 ROM (md5 of the decoded image: 3420b96031078a4ef408cad7bf21a33f).

It is stored purely for the purposes of development: boot, regression and acceptance testing of this emulator. The ROM is presumed to be abandonware. Any rights-holder who objects may open an issue and the image will be removed promptly.

Provenance: raw dump by Steve Evans ("Zephyr"), uploaded to The Dragon Archive (worldofdragon.org) on 26 November 2012, mirrored at github.com/Abdess/retrobios (bios/Dragon/Dragon/d32.rom).

Decode with: `base64 -d d32.rom.b64 > d32.rom`
