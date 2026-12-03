"""Genera musicbox.ico (64x64, con supersampling) sin dependencias externas."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZE = 64
SS = 4  # supersampling
BIG = SIZE * SS

BG = (18, 22, 20)
BORDER = (43, 55, 49)
AMBER = (240, 180, 41)
GREEN = (123, 216, 143)


def in_round_rect(x: float, y: float, x0: float, y0: float, x1: float, y1: float, r: float) -> bool:
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def render_big() -> list[tuple[int, int, int, int]]:
    scale = BIG / SIZE
    pixels = [(0, 0, 0, 0)] * (BIG * BIG)

    outer = (4 * scale, 4 * scale, 60 * scale, 60 * scale, 14 * scale)
    inner = (6 * scale, 6 * scale, 58 * scale, 58 * scale, 12 * scale)

    bars = [
        (17, 40, 21, 40),
        (25, 32, 29, 48),
        (33, 22, 37, 56),
        (41, 30, 45, 50),
        (49, 37, 53, 45),
    ]

    for y in range(BIG):
        for x in range(BIG):
            px = x + 0.5
            py = y + 0.5
            if not in_round_rect(px, py, *outer):
                continue
            if not in_round_rect(px, py, *inner):
                pixels[y * BIG + x] = (*BORDER, 255)
                continue
            color = (*BG, 255)
            for i, (x0, y0, x1, y1) in enumerate(bars):
                if in_round_rect(px, py, x0 * scale, y0 * scale, x1 * scale, y1 * scale, 2 * scale):
                    color = ((*GREEN, 255) if i == 2 else (*AMBER, 255))
                    break
            pixels[y * BIG + x] = color
    return pixels


def downsample(big: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    out = []
    area = SS * SS
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = a = 0
            for dy in range(SS):
                for dx in range(SS):
                    pr, pg, pb, pa = big[(y * SS + dy) * BIG + (x * SS + dx)]
                    r += pr * pa
                    g += pg * pa
                    b += pb * pa
                    a += pa
            if a == 0:
                out.append((0, 0, 0, 0))
            else:
                out.append((r // a, g // a, b // a, a // area))
    return out


def write_ico(path: Path, pixels: list[tuple[int, int, int, int]]) -> None:
    header = struct.pack("<HHH", 0, 1, 1)
    info = struct.pack(
        "<IiiHHIIiiII", 40, SIZE, SIZE * 2, 1, 32, 0, SIZE * SIZE * 4, 0, 0, 0, 0
    )
    data = bytearray()
    for y in range(SIZE - 1, -1, -1):
        for x in range(SIZE):
            r, g, b, a = pixels[y * SIZE + x]
            data += bytes((b, g, r, a))  # BMP = BGRA
    mask_row = ((SIZE + 31) // 32) * 4
    data += b"\x00" * (mask_row * SIZE)

    image = info + bytes(data)
    entry = struct.pack("<BBBBHHII", SIZE, SIZE, 0, 0, 1, 32, len(image), 22)
    path.write_bytes(header + entry + image)


def write_png(path: Path, pixels: list[tuple[int, int, int, int]]) -> None:
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filtro "None" por fila
        for x in range(SIZE):
            r, g, b, a = pixels[y * SIZE + x]
            raw += bytes((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent
    pixels = downsample(render_big())
    ico = base / "musicbox.ico"
    png = base / "musicbox.png"
    write_ico(ico, pixels)
    write_png(png, pixels)
    print(f"iconos: {ico.name} ({ico.stat().st_size} B), {png.name} ({png.stat().st_size} B)")
