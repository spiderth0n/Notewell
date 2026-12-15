"""Generate the PWA icons (PNG via zlib, no imaging dependency) and an SVG."""

from __future__ import annotations

import struct
import zlib

BG = (79, 70, 229)  # indigo-600
FG = (255, 255, 255)

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
    '<rect width="512" height="512" fill="#4f46e5"/>'
    '<path d="M150 380V132h46l120 170V132h46v248h-46L196 210v170z" fill="#fff"/></svg>'
)


def _chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def make_png(size: int) -> bytes:
    """A square icon with a white 'N' glyph inside the maskable safe zone."""
    lo, hi = size * 0.29, size * 0.71
    stroke = size * 0.085
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            on = False
            if lo <= y <= hi and lo <= x <= hi:
                t = (y - lo) / (hi - lo)
                diag_x = lo + t * (hi - lo)
                on = x <= lo + stroke or x >= hi - stroke or abs(x - diag_x) <= stroke * 0.75
            rows.extend(FG if on else BG)
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _chunk(b"IEND", b"")
    )
