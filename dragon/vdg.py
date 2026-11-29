"""Dragon 32 VDG (MC6847) framebuffer decode.

House confidence marks:
  [C] confirmed (real-ROM execution traces in docs/dragon32/s3-vdg-notes.md)
  [S] strong supposition (datasheet / cross-reference emulators)
  [TBD] open (S7 XRoar/MAME conformance)

Wiring law [C, from $FF22/SAM write traces of the real ROM running
PMODE/SCREEN; cross-checked against the Dragon bare-metal emulator
(eyalabraham/Dragon32-RPi-Bare-Metal vdg.c, which follows 6809.org.uk)]:

  PIA1 side B ($FF22 write) bit assignment:
    PB3 = CSS    (colour set select; SCREEN 1,b -> final pb bit3 = b)
    PB4 = GM0    (also INT/EXT alpha select when PB7=0)
    PB5 = GM1
    PB6 = GM2
    PB7 = G/^A   (graphics display enable; set by SCREEN e=1)
  SAM V0-V2 ($FFC0-$FFC5) select the fetch pattern / alpha-SG family
  (on the Dragon they are a mirror; the graphics mode comes from PB).

Graphics mode law (PB7=1), GM = (PB6,PB5,PB4) [C]:
    0 G1C   64x64   4 colour, 1024 B
    1 G1R  128x64   2 colour, 1024 B
    2 G2C  128x64   4 colour, 2048 B
    3 G2R  128x96   2 colour, 1536 B  (PMODE 0)
    4 G3C  128x96   4 colour, 3072 B  (PMODE 1)
    5 G3R  128x192  2 colour, 3072 B  (PMODE 2)
    6 G6C  128x192  4 colour, 6144 B  (PMODE 3)
    7 G6R  256x192  2 colour, 6144 B  (PMODE 4)

Non-graphics [S]: V=0 & PB4=0 -> internal alpha; V=0 & PB4=1 -> external
alpha (bit7 cells = semigraphics-6); V=2 -> SG8, V=4 -> SG12, V=7 -> DMA
(SG24 family) [TBD exact rendering].

Buffer packing law [C, from clean PSET traces, virgin pages]:
  linear buffer; display line L, row bytes = width*bpp//8; bit 7 = the
  leftmost pixel of each byte; code c of a 2-bit byte occupies bits
  (7-2c, 6-2c).  The Dragon ROM's own PSET writes exactly this law
  (x pairs in the 128-wide modes, y pairs in the 96-line modes).

Colour law [S, MC6847 standard]:
  2-bit code + 4*CSS -> 0 green, 1 yellow, 2 blue, 3 red,
                        4 buff, 5 cyan, 6 magenta, 7 orange.
  1-bit modes: on = buff (CSS1) / green (CSS0), off = black.
  Alpha: fg = green/buff per CSS, bg = black; INV (bit 6) swaps.
"""

# Palette indices (values stored in the framebuffer).
GREEN, YELLOW, BLUE, RED, BUFF, CYAN, MAGENTA, ORANGE, BLACK = range(9)

# [S] Approximate NTSC values; refine against XRoar in S7.
RGB = {
    GREEN: (46, 216, 76),
    YELLOW: (247, 243, 89),
    BLUE: (51, 102, 255),
    RED: (204, 51, 51),
    BUFF: (255, 229, 127),
    CYAN: (102, 255, 255),
    MAGENTA: (255, 102, 255),
    ORANGE: (255, 140, 0),
    BLACK: (0, 0, 0),
}

# name -> (width_px, lines, bpp)  [C for the PMODE-reachable modes]
GEOMETRY = {
    "G1C": (64, 64, 2),
    "G1R": (128, 64, 1),
    "G2C": (128, 64, 2),
    "G2R": (128, 96, 1),
    "G3C": (128, 96, 2),
    "G3R": (128, 192, 1),
    "G6C": (128, 192, 2),
    "G6R": (256, 192, 1),
}

_GM_MODES = ("G1C", "G1R", "G2C", "G2R", "G3C", "G3R", "G6C", "G6R")


def mode_name(sam_v, pb):
    """VDG mode name from SAM V0-V2 value and PIA1 PB byte [C/S]."""
    if pb & 0x80:
        return _GM_MODES[(pb >> 4) & 0x07]
    if sam_v == 0:
        return "ALPHA_EXT" if pb & 0x10 else "ALPHA_INT"
    if sam_v == 2:
        return "SG8"
    if sam_v == 4:
        return "SG12"
    if sam_v == 7:
        return "DMA"
    return "UNKNOWN"


def screen_base(sam):
    """Graphics/text buffer base = SAM display offset * $0200 [C]."""
    return sam.screen_base


# ---------------------------------------------------------------- font
# [S] Public-domain 5x7 redraw of the MC6847 internal character set
# (64 codes: 0-31 = @ A-Z [arrows] etc., 32-63 = ASCII punctuation,
# digits).  Each glyph is 7 rows of 5 bits, bit 4 = leftmost dot.
# Codes 27-30 are the Dragon arrow glyphs, 31 a solid block.

def _glyph(rows):
    return [int(r.replace(".", "0").replace("#", "1"), 2) for r in rows]


def _f():
    """Classic 5x7 shapes, hand-redrawn [S]."""
    shapes = {
        "@": ["..#..", ".#.#.", "#...#", "#.#.#", "#...#", "#...#", ".#.#."],
        "A": ["..#..", ".#.#.", "#...#", "#...#", "#####", "#...#", "#...#"],
        "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
        "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
        "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
        "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
        "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
        "G": [".####", "#....", "#....", "#..##", "#...#", "#...#", ".####"],
        "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
        "I": ["..#..", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
        "J": ["...##", "....#", "....#", "....#", "....#", "#...#", ".###."],
        "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
        "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
        "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"],
        "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
        "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
        "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
        "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
        "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
        "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
        "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
        "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
        "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
        "W": ["#...#", "#...#", "#...#", "#...#", "#.#.#", "##.##", "#...#"],
        "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
        "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
        "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
        "^UP": ["..#..", ".#.#.", "#...#", "#####", ".....", ".....", "....."],
        "^DN": [".....", ".....", ".....", "#####", "#...#", ".#.#.", "..#.."],
        "^LT": ["..#..", ".#...", "#####", ".#...", "..#..", ".....", "....."],
        "^RT": ["..#..", "...#.", "#####", "...#.", "..#..", ".....", "....."],
        "BLK": ["#####", "#####", "#####", "#####", "#####", "#####", "#####"],
        " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
        "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
        '"': [".#.#.", ".#.#.", ".....", ".....", ".....", ".....", "....."],
        "#": [".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."],
        "$": ["..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."],
        "%": ["#...#", "...#.", "..#..", ".#...", "#...#", ".....", "....."],
        "&": [".##..", "#..#.", "#.#..", ".#...", "#..#.", "#..#.", ".##.#"],
        "'": ["..#..", "..#..", ".....", ".....", ".....", ".....", "....."],
        "(": ["...#.", "..#..", ".#...", ".#...", ".#...", "..#..", "...#."],
        ")": [".#...", "..#..", "...#.", "...#.", "...#.", "..#..", ".#..."],
        "*": [".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "....."],
        "+": [".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."],
        ",": [".....", ".....", ".....", ".....", "..#..", "..#..", ".#..."],
        "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
        ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
        "/": ["....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."],
        "0": [".###.", "#...#", "#.##.", "#.#.#", "#.###", "#...#", ".###."],
        "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
        "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
        "3": ["####.", "....#", "....#", ".###.", "....#", "#...#", "####."],
        "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
        "5": ["#####", "#....", "####.", "....#", "....#", "#...#", "####."],
        "6": ["..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."],
        "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
        "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
        "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
        ":": [".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."],
        ";": [".....", ".##..", ".##..", ".....", ".##..", ".##..", ".#..."],
        "<": ["....#", "...#.", "..#..", ".#...", "..#..", "...#.", "....#"],
        "=": [".....", ".....", "#####", ".....", "#####", ".....", "....."],
        ">": ["#....", ".#...", "..#..", "...#.", "..#..", ".#...", "#...."],
        "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    }
    return shapes


def _code_to_char(code):
    """[C, oracle dragon_charmap law] 0-31 -> chr(code+$40), 32-63 -> chr."""
    return chr(code + 0x40) if code <= 0x1F else chr(code)


def _glyph_for_code(code):
    arrows = {27: "^UP", 28: "^DN", 29: "^LT", 30: "^RT", 31: "BLK"}
    if code in arrows:
        name = arrows[code]
    else:
        name = _code_to_char(code)
    shapes = _F_CACHE
    if name not in shapes:
        name = "?"
    return _glyph(shapes[name])


_F_CACHE = _f()


# ------------------------------------------------------------- rendering

class Frame:
    """256x192 active area + border, palette-index pixels."""

    def __init__(self):
        self.px = bytearray(256 * 192)
        self.border = BLACK

    def set(self, x, y, idx):
        if 0 <= x < 256 and 0 <= y < 192:
            self.px[y * 256 + x] = idx

    def get(self, x, y):
        return self.px[y * 256 + x] if 0 <= x < 256 and 0 <= y < 192 else self.border

    def to_rgb_rows(self):
        """Yield rows of (r, g, b) tuples, border included."""
        b = RGB[self.border]
        for y in range(192):
            row = []
            for x in range(256):
                row.append(RGB[self.px[y * 256 + x]])
            yield row


def _color_2bit(code, css):
    return code + (4 if css else 0)


def render_graphics(ram, base, name, css):
    """Decode a graphics mode buffer into a Frame [C]."""
    width, lines, bpp = GEOMETRY[name]
    row_bytes = width * bpp // 8
    sx = 256 // width
    sy = 192 // lines
    f = Frame()
    on_color = BUFF if css else GREEN
    for line in range(lines):
        row = base + line * row_bytes
        if row + row_bytes > len(ram):
            break
        for b in range(row_bytes):
            v = ram[row + b]
            if bpp == 1:
                for p in range(8):
                    idx = on_color if (v >> (7 - p)) & 1 else BLACK
                    for dy in range(sy):
                        for dx in range(sx):
                            f.set((b * 8 + p) * sx + dx, line * sy + dy, idx)
            else:
                for p in range(4):
                    code = (v >> (2 * (3 - p))) & 0x03
                    idx = _color_2bit(code, css)
                    for dy in range(sy):
                        for dx in range(sx):
                            f.set((b * 4 + p) * sx + dx, line * sy + dy, idx)
    return f


def render_alpha(ram, base, css):
    """32x16 internal-alpha cells, INV bit 6, semigraphics bit 7 [S]."""
    f = Frame()
    fg = BUFF if css else GREEN
    for cy in range(16):
        for cx in range(32):
            addr = base + cy * 32 + cx
            v = ram[addr] if addr < len(ram) else 0x20
            x0 = cx * 8
            y0 = cy * 12
            if v & 0x80:
                # semigraphics-4 cell: low 4 bits = 2x2 quadrants,
                # bits 4-6 = colour index (0-7) [S, MC6847 datasheet].
                idx = ((v >> 4) & 0x07)
                for qy in range(2):
                    for qx in range(2):
                        if (v >> (qy * 2 + qx)) & 1:
                            for dy in range(6):
                                for dx in range(4):
                                    f.set(x0 + qx * 4 + dx, y0 + qy * 6 + dy, idx)
                continue
            glyph = _glyph_for_code(v & 0x3F)
            fg_c, bg_c = (BLACK, fg) if (v & 0x40) else (fg, BLACK)
            # each glyph row spans a band of the 12-scanline cell [S]
            rowmap = [max(g for g in range(7) if g * 12 // 7 <= sy_ < (g + 1) * 12 // 7) for sy_ in range(12)]
            for sy_ in range(12):
                bits = glyph[rowmap[sy_]]
                for gx in range(8):
                    if gx < 5:
                        idx = fg_c if (bits >> (4 - gx)) & 1 else bg_c
                    else:
                        idx = bg_c
                    f.set(x0 + gx, y0 + sy_, idx)
    return f


def render(machine):
    """Framebuffer of the machine's current VDG state [C/S]."""
    v = machine.sam.vdg_mode
    pb = machine.pia1.b_data
    css = bool(pb & 0x08)
    base = machine.sam.screen_base
    name = mode_name(v, pb)
    if name in GEOMETRY:
        return render_graphics(machine.ram, base, name, css), name
    if name == "ALPHA_INT":
        return render_alpha(machine.ram, base, css), name
    # ALPHA_EXT / SG8 / SG12 / DMA: not rendered yet [TBD S7]
    f = Frame()
    return f, name


def write_png(frame, path):
    """Minimal stdlib PNG writer (grayscale palette) [S]."""
    import struct
    import zlib

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    pal = bytearray()
    for i in range(9):
        pal += bytes(RGB[i])
    raw = bytearray()
    for y in range(192):
        raw.append(0)  # filter type 0
        raw += frame.px[y * 256:(y + 1) * 256]
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 192, 8, 3, 0, 0, 0))
    png += chunk(b"PLTE", bytes(pal))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
