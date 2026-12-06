"""Pure-Python ISO/IEC 18004 QR Code generator (Byte mode, Version 3-L, 29x29) + Pillow PNG."""
from io import BytesIO
import socket
from PIL import Image, ImageDraw

# GF(256) with primitive polynomial 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _EXP[_i + 255] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(nsym: int) -> list[int]:
    g = [1]
    for i in range(nsym):
        # Multiply g by (x - alpha^i) = (x + alpha^i) in GF(256)
        ng = [0] * (len(g) + 1)
        a = _EXP[i]
        for j, gj in enumerate(g):
            ng[j] ^= gj
            ng[j + 1] ^= _gf_mul(gj, a)
        g = ng
    return g


def _rs_encode(data: list[int], nsym: int) -> list[int]:
    gen = _rs_gen_poly(nsym)
    res = list(data) + [0] * nsym
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _encode_qr_v3_l(text: str) -> list[list[bool]]:
    """Encode up to 53 UTF-8 bytes into a 29x29 QR Version 3-L matrix."""
    raw = text.encode("utf-8")
    if len(raw) > 53:
        raise ValueError("URL too long for Version 3-L (max 53 bytes)")

    # Byte mode (0100), 8-bit length, data, terminator, pad bytes (0xEC, 0x11) to 55 data codewords
    bits: list[int] = [0, 1, 0, 0]
    for b in [len(raw)] + list(raw):
        for sh in range(7, -1, -1):
            bits.append((b >> sh) & 1)
    # Terminator
    for _ in range(min(4, 55 * 8 - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | b
        codewords.append(val)

    pad_bytes = [0xEC, 0x11]
    pi = 0
    while len(codewords) < 55:
        codewords.append(pad_bytes[pi % 2])
        pi += 1

    # Version 3-L: 1 block of 55 data codewords + 15 EC codewords
    ec = _rs_encode(codewords, 15)
    all_cw = codewords + ec

    all_bits: list[int] = []
    for cw in all_cw:
        for sh in range(7, -1, -1):
            all_bits.append((cw >> sh) & 1)
    all_bits.extend([0] * 7)  # 7 remainder bits for Version 3

    size = 29
    grid: list[list[bool | None]] = [[None] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: bool, res: bool = True) -> None:
        grid[r][c] = val
        if res:
            reserved[r][c] = True

    # Finder patterns + separators
    def draw_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    if not in_outer:
                        set_mod(r, c, False)
                    else:
                        is_border = dr in (0, 6) or dc in (0, 6)
                        is_inner = 2 <= dr <= 4 and 2 <= dc <= 4
                        set_mod(r, c, is_border or is_inner)

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    # Alignment pattern at (22, 22) for Version 3
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            val = abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0)
            set_mod(22 + dr, 22 + dc, val)

    # Timing patterns
    for i in range(8, size - 8):
        set_mod(6, i, i % 2 == 0)
        set_mod(i, 6, i % 2 == 0)

    # Dark module
    set_mod(size - 8, 8, True)

    # Reserve format info areas
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    # Place data bits in zig-zag
    bit_idx = 0
    col = size - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    b = all_bits[bit_idx] if bit_idx < len(all_bits) else 0
                    bit_idx += 1
                    # Apply Mask 0: (r + c) % 2 == 0
                    masked = bool(b) ^ (((r + c) % 2) == 0)
                    grid[r][c] = masked
        col -= 2
        up = not up

    # Format info for EC Level L (01) + Mask 0 (000) -> BCH = 111011111000100
    fmt = [int(ch) for ch in "111011111000100"]
    # Horizontal & vertical format strips
    h_coords = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
                (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1)]
    v_coords = [(size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8), (size - 5, 8), (size - 6, 8), (size - 7, 8),
                (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    for idx, (r, c) in enumerate(h_coords):
        grid[r][c] = bool(fmt[idx])
    v_fmt = fmt[:7] + fmt[8:]
    for idx, (r, c) in enumerate(v_coords):
        grid[r][c] = bool(v_fmt[idx])
    # Note: (8,8) already set in h_coords[7]; v_coords has 14 items matching fmt[0..6] and fmt[8..14]

    return [[bool(cell) for cell in row] for row in grid]


def render_qr_png_bytes(text: str, box_size: int = 10, border: int = 4) -> bytes:
    matrix = _encode_qr_v3_l(text)
    n = len(matrix)
    img_size = (n + 2 * border) * box_size
    img = Image.new("RGB", (img_size, img_size), "white")
    draw = ImageDraw.Draw(img)
    for r in range(n):
        for c in range(n):
            if matrix[r][c]:
                x0 = (c + border) * box_size
                y0 = (r + border) * box_size
                draw.rectangle([x0, y0, x0 + box_size - 1, y0 + box_size - 1], fill="black")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"
