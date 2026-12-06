#!/usr/bin/env python3
"""Draw original flat MOTOACTV device artwork at 288x288 with a transparent border."""
from pathlib import Path
import struct
import zlib


# Draw the rectangular body, red side trim, dim screen and face legend as tiny vector shapes.
def rounded(x, y, box, radius):
    l, t, r, b = box
    qx = max(l + radius - x, 0, x - (r - radius))
    qy = max(t + radius - y, 0, y - (b - radius))
    return qx*qx + qy*qy <= radius*radius


SHAPES = (
    ((27, 38, 261, 257), 26, (118, 31, 33, 255)),
    ((31, 32, 257, 250), 25, (25, 27, 30, 255)),
    ((40, 43, 248, 239), 17, (54, 59, 64, 255)),
    ((47, 59, 241, 215), 9, (12, 16, 19, 255)),
    ((56, 69, 232, 205), 6, (31, 51, 61, 255)),
    ((56, 69, 232, 100), 5, (44, 69, 80, 255)),
    ((48, 25, 94, 33), 3, (43, 46, 49, 255)),
    ((190, 25, 237, 33), 3, (43, 46, 49, 255)),
    ((257, 84, 264, 112), 3, (207, 63, 59, 255)),
    ((257, 118, 264, 145), 3, (207, 63, 59, 255)),
    ((131, 225, 157, 228), 1, (164, 170, 172, 255)),
    ((74, 84, 132, 87), 1, (165, 205, 216, 255)),
)
DIGITS = {"1": "bc", "0": "abcdef", "2": "abdeg"}
SEGMENTS = {
    "a": (4, 0, 24, 4), "b": (24, 4, 28, 24), "c": (24, 28, 28, 48),
    "d": (4, 48, 24, 52), "e": (0, 28, 4, 48), "f": (0, 4, 4, 24),
    "g": (4, 24, 24, 28),
}
for left, digit in [(72, "1"), (105, "0"), (157, "0"), (190, "2")]:
    for segment in DIGITS[digit]:
        x0, y0, x1, y1 = SEGMENTS[segment]
        SHAPES += (((left+x0, 124+y0, left+x1, 124+y1), 1, (212, 232, 234, 255)),)
SHAPES += (((143, 139, 148, 144), 1, (212, 232, 234, 255)),
           ((143, 158, 148, 163), 1, (212, 232, 234, 255)))


def pixel(x, y):
    for box, radius, color in reversed(SHAPES):
        if rounded(x, y, box, radius):
            return color
    return (0, 0, 0, 0)


def chunk(kind, body):
    return (struct.pack(">I", len(body)) + kind + body
            + struct.pack(">I", zlib.crc32(kind + body)))


if __name__ == "__main__":
    n = 288
    rows = bytearray()
    for y in range(n):
        rows.append(0)
        for x in range(n):
            samples = [pixel(x+dx, y+dy) for dx in (0.25, 0.75) for dy in (0.25, 0.75)]
            covered = [p for p in samples if p[3]]
            rgb = [sum(p[i] for p in covered)//len(covered) for i in range(3)] if covered else [0]*3
            rows.extend(rgb+[255*len(covered)//4])
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">II5B", n, n, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))
    Path(__file__).with_name("res").joinpath("raw", "motoactv.png").write_bytes(png)
