# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
"""Dragon 32 machine layer: bus, SAM, PIAs, frame scheduler.

Built around the from-scratch m6809 core (ported from the SuperPET
Rung E core, github.com/telperion2025/Commodore_PET pet6809/).

House confidence marks:
  [C] confirmed (source in docs/dragon32/port-tables.md + DragonPy oracle)
  [S] strong supposition
  [TBD] open

Memory map [C]:
  $0000-$7FFF  32 KB DRAM
  $8000-$BFFF  16 KB ROM
  $FF00-$FF03  PIA0, $FF20-$FF23 PIA1
  $FFC0-$FFDF  SAM registers (write-only bit-pairs)
  Reset comes up in SAM map type 0: the ROM is mirrored across the
  whole upper 32K ($8000-$FFFF) except the PIA/SAM holes, so the
  $FFFE/$FFFF reset vector reads ROM $BFFE/$BFFF = $B3B4 [C, verified
  against the ROM image].  Map type 1: $8000-$BFFF ROM, $C000-$FFFF
  unmapped; the vector region $FFF0-$FFFF keeps its ROM mirror so IRQ
  vectors stay valid [S, verified empirically by boot].

Frame law [S]: NTSC, 262 lines x 228 cycles = 59736 cycles @ 0.894886
MHz ~= 60 Hz.  One !FS (vertical sync) falling edge per frame feeds
PIA0 CB1; the ROM enables its IRQ via $FF03 bit 0 [C].
"""

from m6809.core import CPU6809
from dragon.keyboard import Keyboard, KEY_MATRIX

# Traced Dragon shift law [C, PRINT{k} echo probe through the real
# ROM]: SHIFT+1..9 = ! " # $ % & ' ( ); SHIFT+0 and SHIFT+@ type
# NOTHING; SHIFT+, . - ; : / = < > = + * ?.  Host chars needing SHIFT:
_CHAR_SHIFT_KEY = {
    "!": "1", '"': "2", "#": "3", "$": "4", "%": "5",
    "&": "6", "'": "7", "(": "8", ")": "9",
    "<": ",", ">": ".", "=": "-", "+": ";",
    "*": ":", "?": "/",
}

from dragon.screen import screen_text

# SAM display interleave, flat factor [S]: the SAM fetches display
# bytes in 3 of every 4 T slots and hands the CPU the 4th, so the
# 6809 e-clock = T/4 = 0.894886 MHz during display.  Our core counts
# e-cycles, so a real 60 Hz frame (262 lines x 228 T = 59736 T)
# holds 59736 // 4 = 14934 e-cycles.  Before S7 the frame budget was
# the full T count, running the CPU 4x fast per frame with FS edges
# at 15 Hz; per-mode exactness (graphics modes stealing differently,
# blanking-line credit) is deferred to the live XRoar comparison.
FRAME_T = 262 * 228
FRAME_CYCLES = FRAME_T // 4
RESET_VECTOR = 0xFFFE

ROM_BASE = 0x8000
PIA0_BASE = 0xFF00
PIA1_BASE = 0xFF20
SAM_BASE = 0xFFC0


class SAM:
    """MC6883 register block at $FFC0-$FFDF [C, datasheet law]:
    $FFC0/$FFC1 V0, C2/C3 V1, C4/C5 V2   (VDG mode mirror bits)
    $FFC6-$FFD3  F0-F6                   (display offset, 512-byte pages)
    $FFD4/D5     P                       (page bit, unused here)
    $FFD6-$FFD9  S0/S1                   (MPU rate)
    $FFDA-$FFDD  R0/R1                   (RAM size)
    $FFDE/$FFDF  TY                      (memory map type)
    Even address clears the bit, odd sets it.
    """

    def __init__(self):
        self.vdg_mode = 0      # V0-V2
        self.display_offset = 0  # F0-F6
        self.mpu_rate = 0      # S0-S1
        self.ram_size = 0      # R0-R1
        self.map_type = 0      # TY

    def write(self, addr, value):
        reg = (addr - SAM_BASE) >> 1
        bit = addr & 1
        if reg <= 2:
            self.vdg_mode = (self.vdg_mode & ~(1 << reg)) | (bit << reg)
        elif reg <= 9:
            f = reg - 3
            self.display_offset = (self.display_offset & ~(1 << f)) | (bit << f)
        elif reg == 0xA:
            pass  # page bit: unused [S]
        elif reg in (0xB, 0xC):
            b = reg - 0xB
            self.mpu_rate = (self.mpu_rate & ~(1 << b)) | (bit << b)
        elif reg in (0xD, 0xE):
            b = reg - 0xD
            self.ram_size = (self.ram_size & ~(1 << b)) | (bit << b)
        else:  # reg == 0xF: TY
            self.map_type = bit

    @property
    def screen_base(self):
        return self.display_offset * 0x200


class PIA:
    """Minimal MC6821 [C].  Two sides; per side: data/DDR register
    selected by control bit 2, C1 edge flag in control bit 7, C1 IRQ
    enable in control bit 0, edge polarity in control bit 1 (1=rising).
    The C1 flag clears on a read of the side's data register [C].
    """

    def __init__(self, name):
        self.name = name
        self.a_ctrl = 0
        self.b_ctrl = 0
        self.a_data = 0
        self.b_data = 0
        self.a_ddr = 0
        self.b_ddr = 0
        self.a_c1_flag = False
        self.b_c1_flag = False
        # callbacks
        self.on_a_read = None     # callable -> PA byte (input side)
        self.on_b_write = None    # callable(PB byte) (output side)
        self.on_b_a_write = None  # PIA1 PA2-7: 6-bit DAC [TBD S5]
        self.irq = None           # set by machine when IRQA|IRQB

    def read_ctrl(self, side):
        flag = self.a_c1_flag if side == "a" else self.b_c1_flag
        ctrl = self.a_ctrl if side == "a" else self.b_ctrl
        return (ctrl & 0x3F) | ((0x40 if ctrl & 0x20 else 0)) | (0x80 if flag else 0)

    def read_data(self, side):
        ctrl = self.a_ctrl if side == "a" else self.b_ctrl
        if not (ctrl & 0x04):
            return self.a_ddr if side == "a" else self.b_ddr
        if side == "a":
            self.a_c1_flag = False
            if self.on_a_read:
                return self.on_a_read() & 0xFF
            return self.a_data
        self.b_c1_flag = False
        return self.b_data

    def write_ctrl(self, side, value):
        if side == "a":
            self.a_ctrl = value & 0x3F
        else:
            self.b_ctrl = value & 0x3F

    def write_data(self, side, value):
        ctrl = self.a_ctrl if side == "a" else self.b_ctrl
        if not (ctrl & 0x04):
            if side == "a":
                self.a_ddr = value
            else:
                self.b_ddr = value
            return
        if side == "a":
            self.a_data = value
            if self.on_b_a_write:
                self.on_b_a_write(value)
        else:
            self.b_data = value
            if self.on_b_write:
                self.on_b_write(value)

    def c1_edge(self, side, rising=True):
        ctrl = self.a_ctrl if side == "a" else self.b_ctrl
        polarity = bool(ctrl & 0x02)
        if polarity == rising:
            if side == "a":
                self.a_c1_flag = True
            else:
                self.b_c1_flag = True

    def irq_active(self):
        a = self.a_c1_flag and (self.a_ctrl & 0x01)
        b = self.b_c1_flag and (self.b_ctrl & 0x01)
        return bool(a or b)

    def reset(self):
        """Hardware RESET line law [C MC6821]: all registers cleared
        (ctrl -> 0, DDR select -> DDR, data = 0, C1 flags dropped)."""
        self.a_ctrl = self.b_ctrl = 0
        self.a_data = self.b_data = 0
        self.a_ddr = self.b_ddr = 0
        self.a_c1_flag = self.b_c1_flag = False


class DragonMachine:
    def __init__(self, rom, ram_size=0x8000, rom2=None):
        if len(rom) != 0x4000:
            raise ValueError("Dragon 32 ROM must be 16 KB")
        self.rom = bytes(rom)
        self.rom2 = bytes(rom2) if rom2 is not None else None
        if self.rom2 is not None and len(self.rom2) != 0x4000:
            raise ValueError("Dragon 64 ROM 2 must be 16 KB")
        self.ram = bytearray(ram_size)
        self.cartridge = None  # set before CPU reset touches the bus [S6]
        self.acia = None  # D64 RS-232 6551, rom2 machines only
        self.cpu = CPU6809(bus=self)
        self.sam = SAM()
        self.pia0 = PIA("PIA0")
        self.pia1 = PIA("PIA1")
        self.keyboard = Keyboard()
        self.pia0.on_a_read = lambda: self.keyboard.rows_for_columns(self.pia0.b_data)
        # PIA1 PB write: VDG control on PB3-PB7 [C]; PB1 1-bit sound, PB2
        # D64 ROM select [C: ROM 2 wins when PB2 is driven low; PB2 is an
        # input (pulled high) while DDRB bit 2 is clear, giving ROM 1]
        if self.rom2 is not None:
            from dragon.acia import ACIA6551
            self.acia = ACIA6551(clock_hz=FRAME_CYCLES * 60)
        self.frames = 0
        self.cpu.reset()
        self._frame_end = self.cpu.cycles + FRAME_CYCLES

    # ------------------------------------------------------------- bus law
    def read(self, addr):
        addr &= 0xFFFF
        if PIA0_BASE <= addr < PIA0_BASE + 4:
            return self._pia_access(self.pia0, addr - PIA0_BASE, read=True)
        if PIA1_BASE <= addr < PIA1_BASE + 4:
            return self._pia_access(self.pia1, addr - PIA1_BASE, read=True)
        if SAM_BASE <= addr < SAM_BASE + 0x20:
            return 0x00  # SAM regs are write-only; reads unmapped [S]
        if self.acia is not None and 0xFF04 <= addr < 0xFF08:
            # D64 6551 ACIA at $FF04-$FF07 [C register map]
            if addr == 0xFF04:
                return self.acia.read_data()
            if addr == 0xFF05:
                return self.acia.read_status()
            return 0x00  # command/control are write-only [S]
        if addr < ROM_BASE:
            return self.ram[addr] if addr < len(self.ram) else 0x00
        # upper 32K
        rom = self.selected_rom()
        # a mounted cartridge overrides everything in $C000-$FFDF in
        # BOTH map types [C: the boot probe at $B438 reads $C000 while
        # the SAM is still in map type 0, so real carts must win over
        # the ROM mirror by address decode]
        if self.cartridge is not None and 0xC000 <= addr < 0xFFE0:
            return self.cartridge.read(addr)
        if addr >= 0xFFE0:
            # vectors keep the ROM mirror in both map types [S]
            return rom[(addr - ROM_BASE) & 0x3FFF]
        if self.sam.map_type == 0:
            return rom[(addr - ROM_BASE) & 0x3FFF]
        if addr < 0xC000:
            if self._sam_64k() and addr < len(self.ram):
                return self.ram[addr]
            return rom[addr - ROM_BASE]
        # map 1, $C000-$FFDF: RAM on a 64K machine [C: BOOT64 downloader
        # copies ROM 2 into RAM $C000-$FEFF via map 0/1 alternation]
        if addr < len(self.ram):
            return self.ram[addr]
        return 0x00  # unpopulated cartridge space [S] (no DOS)

    def _sam_64k(self):
        # 64K RAM option: SAM R1 set ("M1", $FFDD) [C: ECBO64 equates
        # call it the 64K RAM option, and the 64K BASIC runs its 6809
        # stack at $BF28 in map 1]. Only meaningful with 64K physical
        # RAM; a 32K machine never covers $8000+ regardless.
        return (len(self.ram) >= 0x10000
                and (self.sam.ram_size & 2) != 0)

    def selected_rom(self):
        # PIA1 PB2 ROM select [C]: PB2 driven low (DDR bit 2 = output,
        # data bit 2 = 0) selects ROM 2; otherwise PB2 is an input
        # pulled high and ROM 1 serves the $8000-$BFFF mirror.
        # (The CPU reset reads the bus before the PIAs exist [S6 lesson],
        # hence the getattr guard.)
        pia1 = getattr(self, "pia1", None)
        if (self.rom2 is not None and pia1 is not None
                and (pia1.b_ddr & 0x04)
                and not (pia1.b_data & 0x04)):
            return self.rom2
        return self.rom

    def write(self, addr, value):
        addr &= 0xFFFF
        value &= 0xFF
        if PIA0_BASE <= addr < PIA0_BASE + 4:
            self._pia_access(self.pia0, addr - PIA0_BASE, value, read=False)
            return
        if PIA1_BASE <= addr < PIA1_BASE + 4:
            self._pia_access(self.pia1, addr - PIA1_BASE, value, read=False)
            return
        if SAM_BASE <= addr < SAM_BASE + 0x20:
            self.sam.write(addr, value)
            return
        if self.acia is not None and 0xFF04 <= addr < 0xFF08:
            if addr == 0xFF04:
                self.acia.write_data(value)
            elif addr == 0xFF06:
                self.acia.write_command(value)
            elif addr == 0xFF07:
                self.acia.write_control(value)
            return  # ACIA register space is not RAM [S]
        if addr < ROM_BASE:
            if addr < len(self.ram):
                self.ram[addr] = value
            return
        if self.sam.map_type == 1:
            if addr < 0xC000:
                if self._sam_64k() and addr < len(self.ram):
                    self.ram[addr] = value  # 64K option: real RAM [C]
                    return
                # D32 alias law: ROM appears on the bus while RAM is
                # write-selected; net effect copies the selected ROM byte
                # into RAM [C]. Lost when RAM does not cover the address.
                if addr < len(self.ram):
                    self.ram[addr] = self.read(addr)
                return
            # $C000-$FFDF: RAM on a 64K machine [C]; lost otherwise
            if addr < len(self.ram):
                self.ram[addr] = value
            return
        # map 0: writes into the upper 32K are ignored [S]

    def _pia_access(self, pia, offset, value=0, read=False):
        side = "a" if offset in (0, 1) else "b"
        reg_ctrl = offset & 1
        if read:
            value = pia.read_ctrl(side) if reg_ctrl else pia.read_data(side)
            self._update_irq()  # a data read may have cleared the C1 flag
            return value
        if reg_ctrl:
            pia.write_ctrl(side, value)
        else:
            pia.write_data(side, value)
        self._update_irq()
        return None

    def _update_irq(self):
        # PIA0 IRQ lines feed the 6809 IRQ; PIA1 lines (CART via CB1,
        # cassette via CA1) feed FIRQ [C port-tables.md]
        self.cpu.irq_line = self.pia0.irq_active()
        self.cpu.firq_line = self.pia1.irq_active()

    # ---------------------------------------------- cartridge (S6) [C]
    def mount_cart(self, cartridge):
        """Mount a dragon.cartridge.Cartridge into $C000-$FEFF."""
        from dragon.cartridge import Cartridge
        if not isinstance(cartridge, Cartridge):
            cartridge = Cartridge(cartridge)
        self.cartridge = cartridge
        return cartridge

    def unmount_cart(self):
        self.cartridge = None

    def cart_assert(self):
        """CART line pulled low (active): falling edge on PIA1 CB1.
        After boot the ROM configures CB1 for RISING edges (b_ctrl
        bit 1 set [C]), so the flag latches on cart_release(); if a
        program reprograms the polarity the matching edge wins."""
        self.pia1.c1_edge("b", rising=False)
        self._update_irq()

    def cart_release(self):
        self.pia1.c1_edge("b", rising=True)
        self._update_irq()

    # -------------------------------------------------------- frame scheduler
    def step(self):
        """One instruction; raises FS edges at 60 Hz boundaries."""
        self.cpu.step()
        if self.acia is not None:
            self.acia.step(self.cpu.cycles)
        while self.cpu.cycles >= self._frame_end:
            self._frame_end += FRAME_CYCLES
            self.frames += 1
            # FS falling edge -> PIA0 CB1 (VSYNC) [C]
            self.pia0.c1_edge("b", rising=False)
            self._update_irq()

    def reset(self):
        """Machine reset [C]: the RESET line resets the CPU AND both
        MC6821 PIAs; RAM content survives (warm start), SAM latches
        survive [S] (the SAM has no reset input)."""
        self.cpu.reset()
        self.pia0.reset()
        self.pia1.reset()

    def run_frames(self, n):
        for _ in range(n):
            target = self._frame_end
            while self.cpu.cycles < target:
                self.step()

    # ---------------------------------------------------------- text screen
    def screen_text(self):
        return screen_text(self.ram, self.sam.screen_base)

    def screen_string(self):
        return "\n".join(self.screen_text())

    # -------------------------------------------------------------- typing
    def type_line(self, text, press_frames=3, release_frames=3):
        """Type characters through the real matrix; hold long enough for
        the ROM's change-detect scanner (multi-frame law, Ace lesson).
        '\\r' maps to ENTER; a {...} group types its literal with SHIFT
        held, e.g. type_line('CSAVE {2}T{2}') -> SHIFT+2 = quotes."""
        i = 0
        while i < len(text):
            ch = text[i]
            shifted = False
            if ch == "{":
                j = text.index("}", i + 1)
                ch = text[i + 1:j]
                shifted = True
                i = j + 1
            else:
                i += 1
            if ch == "\r":
                name = "ENTER"
            elif not shifted and ch in _CHAR_SHIFT_KEY:
                # auto-shift: host punctuation -> SHIFT + Dragon key
                name = _CHAR_SHIFT_KEY[ch]
                shifted = True
            else:
                name = ch.upper()
            pos = KEY_MATRIX.get(name)
            if pos is None:
                raise ValueError("no matrix key for %r" % ch)
            col, row = pos
            if shifted:
                self.keyboard.down(*KEY_MATRIX["SHIFT"])
            self.keyboard.down(col, row)
            self.run_frames(press_frames)
            self.keyboard.up(col, row)
            if shifted:
                self.keyboard.up(*KEY_MATRIX["SHIFT"])
            self.run_frames(release_frames)

    # -- VDG framebuffer (S3) ------------------------------------------
    def vdg_mode_name(self):
        """Current VDG mode name [C wiring law, dragon.vdg]."""
        from dragon import vdg
        return vdg.mode_name(self.sam.vdg_mode, self.pia1.b_data)

    def framebuffer(self):
        """Render the current VDG state to a 256x192 palette-index
        frame (dragon.vdg.Frame) plus mode name."""
        from dragon import vdg
        return vdg.render(self)
